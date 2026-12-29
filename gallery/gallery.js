/* Static museum viewer. collection.js supplies local assets and provenance.
   Three.js r180 + GLTFLoader, OrbitControls, RoomEnvironment are loaded on demand. */
(() => {
  "use strict"
  const el = id => document.getElementById(id)
  const make = (tag, text, cls) => {
    const node = document.createElement(tag)
    if (text) node.textContent = text
    if (cls) node.className = cls
    return node
  }
  const num = n => String(n).padStart(2, "0")
  const items = (window.COLLECTION || []).filter(v => v?.title && v.render)
  if (!items.length) {
    el("empty").hidden = false
    el("paging").hidden = true
    return
  }

  const stage = el("stage")
  const catalog = el("catalog")
  const modes = Array.from(el("modes").querySelectorAll("button"))
  let active = -1
  let angle = 0
  let views = []
  let model = null
  let request = null
  let threeReady = null

  const key = index => items[index].id || "item-" + (index + 1)
  const hash = index => "#" + encodeURIComponent(key(index))
  function label(id, value) {
    el(id).textContent = value || ""
    el(id).hidden = !value
  }

  function select(index) {
    if (active === index) return
    active = index
    const item = items[index]
    document.title = item.title + " · 器物图录"
    el("folio").replaceChildren(num(index+1), make("span", "  /  " + num(items.length)))
    for (const [i, link] of Array.from(catalog.children).entries()) {
      link.setAttribute("aria-current", String(i === active))
    }

    label("no", "图录 " + num(index+1))
    label("period", item.subtitle)
    label("title", item.title)
    const facts = el("facts")
    facts.replaceChildren()
    for (const [name, value] of [["材质",item.material],["尺寸",item.dimensions],["制作",item.maker]]) {
      if (value) facts.append(make("dt",name), make("dd",value))
    }
    const notes = el("notes")
    notes.replaceChildren()
    for (const [name, value] of [["实物依据",item.observed],["推定部分",item.inferred],["建模方法",item.method]]) {
      if (!value) continue
      const row = make("div")
      row.append(make("h2",name),make("p",value))
      notes.append(row)
    }
    for (const block of [facts,notes]) block.hidden = !block.childElementCount
    el("files").hidden = !item.glb && !item.blend
    for (const format of ["glb","blend"]) {
      el(format).hidden = !item[format]
      if (item[format]) el(format).href = item[format]
      else el(format).removeAttribute("href")
    }
    const credit = el("credit")
    label("credit", item.credit)
    if (item.source && /^https?:\/\//i.test(item.source)) {
      const link = make("a", item.credit || "查阅原始资料")
      link.href = item.source
      link.target = "_blank"
      link.rel = "noopener noreferrer"
      credit.replaceChildren(link)
      credit.hidden = false
    }
    angle = 0
    views = [{label:"全貌",src:item.render}, ...(item.views || []).filter(v => v.src)]
    const angles = el("angles")
    angles.replaceChildren()
    if (views.length > 1) views.forEach((view, i) => {
      const button = make("button")
      const img = make("img")
      img.alt = ""
      img.src = view.src
      button.append(img, view.label || "视角 " + (i+1))
      button.onclick = () => {
        angle = i
        show("render")
      }
      angles.append(button)
    })
    show("render")
  }

  function picture(src, description, tag) {
    const button = make("button", null, "photo")
    button.setAttribute("aria-label","放大查看" + description)
    const image = make("img")
    image.alt = description
    image.onerror = () => {
      button.replaceChildren(make("span",description + "读取失败"))
      button.disabled = true
    }
    image.src = src
    button.append(image)
    if (tag) button.append(make("span", tag))
    button.onclick = () => zoomInto(src, description)
    return button
  }

  function show(mode) {
    request?.abort()
    model?.dispose()
    el("wire").onclick = el("reset").onclick = null
    model = null
    const item = items[active]
    const view = views[angle]
    for (const button of modes) {
      const kind = button.dataset.mode
      button.hidden = (kind === "compare" && !item.reference) || (kind === "model" && !item.glb)
      button.setAttribute("aria-pressed", String(kind === mode))
    }
    el("angles").hidden = views.length < 2 || mode !== "render"
    Array.from(el("angles").children).forEach((button,i) => button.setAttribute("aria-pressed",String(i === angle)))
    el("open").hidden = mode === "model"
    el("open").title = mode === "compare" ? "并排放大对照" : "查看大图"
    el("open").setAttribute("aria-label",el("open").title)
    el("open").onclick = () => mode === "compare"
      ? zoomInto(item.reference, item.title + " · 参考原图与渲染图", item.render)
      : zoomInto(view.src, item.title + " · " + (angle ? view.label : "渲染图"))
    el("model-note").hidden = el("model-tools").hidden = true
    stage.dataset.mode = mode
    stage.replaceChildren()
    if (mode === "render") {
      stage.append(picture(view.src,item.title + " · " + (angle ? view.label : "渲染图")))
    } else if (mode === "compare") {
      stage.append(picture(item.reference,item.title + " · 参考原图","参考原图"),
                   picture(item.render,item.title + " · 渲染图","渲染图"))
    } else {
      request = new AbortController()
      openModel(item,request.signal)
    }
  }

  // Keep the interactive view optional. Failed GLB/WebGL loads never replace the
  // source render or prevent access to the BLEND/GLB download links.
  function loadScript(path) {
    return new Promise((resolve,reject) => {
      const script = make("script")
      script.src = path
      script.onload = () => { script.remove(); resolve() }
      script.onerror = () => { script.remove(); reject(new Error("脚本未载入")) }
      document.head.append(script)
    })
  }
  const embedded = new Map()
  window.GALLERY_GLB = (id,data) => embedded.get(id)?.(data)

  async function bytes(item,signal) {
    if (location.protocol !== "file:") {
      const response = await fetch(item.glb,{signal})
      if (!response.ok) throw new Error("GLB 文件未载入")
      return response.arrayBuffer()
    }
    if (item.embed) {
      let encoded
      const accept = data => { encoded = data }
      embedded.set(item.id,accept)
      try {
        await loadScript(item.embed)
        if (encoded && !signal.aborted) {
          const raw = atob(encoded)
          const result = new Uint8Array(raw.length)
          for (let i=0;i<raw.length;i++) result[i] = raw.charCodeAt(i)
          return result.buffer
        }
      } catch (e) {
        console.warn(e.message)
      } finally {
        if (embedded.get(item.id) === accept) embedded.delete(item.id)
      }
    }
    if (signal.aborted) return
    return new Promise((resolve,reject) => {
      const name = item.glb.split("/").pop()
      const field = make("label", "当前为离线浏览，请选择本地模型 " + name, "empty")
      const picker = make("input")
      picker.type = "file"
      picker.accept = ".glb"
      picker.onchange = () => {
        const file = picker.files[0]
        if (!file) return
        if (file.name !== name) {
          field.firstChild.textContent = "文件名不符，请选择 " + name
          return
        }
        resolve(file.arrayBuffer())
      }
      signal.addEventListener("abort", () => reject(signal.reason),{once:true})
      field.append(picker)
      stage.replaceChildren(field)
    })
  }

  function releaseMeshes(root) {
    const meshes = new Set(), textures = new Set(), materials = new Set()
    root.traverse(node => {
      if (node.geometry) meshes.add(node.geometry)
      if (node.material) for (const material of [].concat(node.material)) {
        materials.add(material)
        for (const value of Object.values(material)) if (value?.isTexture) textures.add(value)
      }
    })
    for (const tex of textures) {
      tex.dispose()
      tex.image?.close?.()
    }
    for (const obj of [...meshes,...materials]) obj.dispose()
  }

  async function openModel(item,signal) {
    stage.append(make("p","正在读取三维模型…","empty"))
    let root,renderer,environment,controls,resizer
    function dispose() {
      resizer?.disconnect()
      controls?.dispose()
      if (root) releaseMeshes(root)
      environment?.dispose()
      renderer?.dispose()
      renderer?.forceContextLoss()
    }
    try {
      threeReady ??= loadScript("vendor/three-viewer.js").catch(e => {threeReady=null;throw e})
      const [buffer] = await Promise.all([bytes(item,signal),threeReady])
      if (signal.aborted) return
      const T = window.Gallery3D
      const manager = new T.LoadingManager()
      manager.setURLModifier(url => {
        if (/^(blob:|data:)/i.test(url)) return url
        throw new Error("仅支持内嵌资源的 GLB 模型")
      })
      const content = await new T.GLTFLoader(manager).parseAsync(buffer,"")
      root = content.scene
      if (signal.aborted) return dispose()

      const scene = new T.Scene()
      const bounds = new T.Box3().setFromObject(root,true)
      const radius = bounds.getBoundingSphere(new T.Sphere()).radius
      if (!(radius > 0 && Number.isFinite(radius))) throw new Error("模型边界为空")
      // Center and normalize only in the preview; downloaded dimensions stay intact.
      const group = new T.Group()
      group.scale.setScalar(1/radius)
      group.position.copy(bounds.getCenter(new T.Vector3())).multiplyScalar(-1/radius)
      group.add(root)
      root.traverse(node => { if (node.isLight) node.visible = false })
      scene.add(group)
      renderer = new T.WebGLRenderer({antialias:true,alpha:true})
      renderer.setPixelRatio(Math.min(2,window.devicePixelRatio))
      renderer.toneMapping = T.ACESFilmicToneMapping
      renderer.toneMappingExposure = item.exposure ?? 0.74
      const studio = new T.RoomEnvironment()
      const pmrem = new T.PMREMGenerator(renderer)
      environment = pmrem.fromScene(studio,0.04)
      scene.environment = environment.texture
      scene.environmentIntensity = .64
      studio.dispose()
      pmrem.dispose()
      const light = new T.DirectionalLight(0xfff6e9,1.15)
      light.position.set(-3,5,3)
      scene.add(light)
      const canvas = renderer.domElement
      canvas.tabIndex = 0
      canvas.setAttribute("aria-label",item.title + "。方向键旋转模型，加减键缩放，Home 复位。")
      const camera = new T.PerspectiveCamera(36,1,0.01,100)
      const view = new T.Vector3(0.24,0.28,1).normalize()
      // Project the artwork in camera space. A box enclosing a hollow vessel
      // includes empty corners and can leave substantial unused space.
      const across = new T.Vector3().crossVectors(camera.up,view).normalize()
      const up = new T.Vector3().crossVectors(view,across)
      const fitDistance = aspect => {
        const point = new T.Vector3()
        const slope = Math.tan(camera.fov * Math.PI/360) * .81
        let distance = controls.minDistance
        group.updateMatrixWorld(true)
        root.traverseVisible(node => {
          if (!node.isMesh) return
          const attr = node.geometry.attributes.position
          for (let i=0;i<attr.count;i++) {
            point.fromBufferAttribute(attr,i).applyMatrix4(node.matrixWorld)
            const extent = Math.max(Math.abs(point.dot(across))/aspect,Math.abs(point.dot(up)))
            distance = Math.max(distance,point.dot(view)+extent/slope)
          }
        })
        return distance
      }
      controls = new T.OrbitControls(camera,canvas)
      controls.enablePan = false
      controls.minDistance = 1.03
      controls.maxDistance = 22
      const draw = () => renderer.render(scene,camera)
      const frame = () => {
        const width = stage.clientWidth, height = stage.clientHeight
        if (!width || !height) return
        renderer.setSize(width,height,false)
        camera.aspect = width/height
        camera.updateProjectionMatrix()
        camera.position.copy(view).multiplyScalar(fitDistance(camera.aspect))
        controls.update()
        draw()
      }
      function orbit(horizontal,vertical) {
        const pos = camera.position
        const r = pos.length()
        const polar = Math.acos(Math.max(-1,Math.min(1,pos.y/r)))
        pos.setFromSphericalCoords(r,Math.max(.01,Math.min(Math.PI-.01,polar+vertical)),Math.atan2(pos.x,pos.z)+horizontal)
      }
      canvas.onkeydown = event => {
        switch (event.key) {
          case "ArrowLeft": orbit(-.18,0); break
          case "ArrowRight": orbit(.18,0); break
          case "ArrowUp": orbit(0,-.18); break
          case "ArrowDown": orbit(0,.18); break
          case "+": case "=": camera.position.multiplyScalar(.9); break
          case "-": camera.position.multiplyScalar(1.1); break
          case "Home": frame(); break
          default: return
        }
        controls.update()
        event.preventDefault()
        event.stopPropagation()
      }
      controls.addEventListener("change",draw)
      el("wire").setAttribute("aria-pressed","false")
      el("wire").onclick = () => {
        const wire = el("wire").getAttribute("aria-pressed") !== "true"
        root.traverse(node => {
          if (node.isMesh) [].concat(node.material).forEach(m => {m.wireframe = wire})
        })
        el("wire").setAttribute("aria-pressed",String(wire))
        draw()
      }
      el("reset").onclick = frame
      stage.replaceChildren(canvas)
      frame()
      resizer = new ResizeObserver(frame)
      resizer.observe(stage)
      el("model-note").hidden = el("model-tools").hidden = false
      model = {dispose}
    } catch (e) {
      dispose()
      if (signal.aborted) return
      stage.replaceChildren(make("p","三维视图未能打开。请切换至渲染图，或下载模型在 Blender 中查看。","empty"))
      console.warn(e.message)
    }
  }

  const box = el("lightbox")
  const loupe = el("loupe")
  const detail = el("detail")
  let scale = 1, dx = 0, dy = 0, drag
  function pan() {
    const w = detail.clientWidth,h = detail.clientHeight
    const photos = el("pair").hidden ? [detail] : [detail, el("second")]
    // Use the same zoom and drag for both photos. Each crop is clamped at
    // its own image boundary because the original framing need not match.
    const clamps = photos.map(photo => {
      const ratio = photo.naturalWidth/photo.naturalHeight
      return {
        photo,
        x: Math.max(0,(Math.min(w, h*ratio)*scale - w)/2) || 0,
        y: Math.max(0,(Math.min(h, w/ratio)*scale - h)/2) || 0
      }
    })
    const limit = (v,max) => Math.min(max,Math.max(-max,v))
    dx = limit(dx, Math.max(...clamps.map(c=>c.x)))
    dy = limit(dy, Math.max(...clamps.map(c=>c.y)))
    for (const {photo,x,y} of clamps)
      photo.style.transform = 'translate(' + limit(dx,x) + 'px,' + limit(dy,y) + 'px) scale(' + scale + ')'
    loupe.style.cursor = scale === 1 ? "zoom-in" : "grab"
  }
  function zoom(factor) {
    scale = Math.max(1, Math.min(6,factor))
    el("fit").textContent = Math.round(scale*100) + "%"
    el("less").disabled = scale === 1
    el("more").disabled = scale === 6
    pan()
  }
  function zoomInto(src,description,compare) {
    el("pair").hidden = !compare
    if (compare) {
      el("second").src = compare
      el("second").alt = items[active].title + " · 渲染图"
    }
    detail.src = src
    detail.alt = compare ? items[active].title + " · 参考原图" : description
    label("lightbox-title",description)
    box.showModal()
    dx = dy = 0
    zoom(1)
  }
  el("less").onclick = () => zoom(scale/1.5)
  el("more").onclick = () => zoom(scale*1.5)
  el("fit").onclick = () => zoom(1)
  el("close").onclick = () => box.close()
  loupe.onpointerdown = e => {
    loupe.setPointerCapture(e.pointerId)
    drag = {x:e.clientX,y:e.clientY,left:dx,top:dy}
  }
  loupe.onpointermove = e => {
    if (!drag) return
    dx = drag.left + e.clientX - drag.x
    dy = drag.top + e.clientY - drag.y
    pan()
  }
  loupe.onpointerup = e => {
    if (drag && Math.hypot(e.clientX-drag.x,e.clientY-drag.y)<4) zoom(scale===1 ? 2 : 1)
    drag = null
  }
  loupe.onpointercancel = () => { drag=null }
  loupe.addEventListener("wheel", e => {
    e.preventDefault()
    zoom(scale * (e.deltaY>0 ? .9 : 1.1))
  },{passive:false})
  window.addEventListener("resize", () => {if(box.open)pan()})

  function go(index) {
    const i = (index + items.length) % items.length
    if (hash(i) !== location.hash) location.hash = hash(i)
    select(i)
    window.scrollTo(0,0)
  }
  function fromURL() {
    if (box.open) box.close()
    select(Math.max(0,items.findIndex((_,i) => hash(i) === location.hash)))
  }
  // Use the fragment for the selected object even after skipping navigation.
  document.querySelector(".skip").onclick = event => {
    event.preventDefault()
    stage.focus()
    stage.scrollIntoView({block:"nearest"})
  }
  for (const button of modes) button.onclick = () => {
    if (button.dataset.mode !== stage.dataset.mode) show(button.dataset.mode)
  }
  el("paging").hidden = catalog.hidden = items.length < 2
  items.forEach((item,i) => {
    const link = make("a")
    link.href = hash(i)
    const thumb = make("img")
    thumb.src = item.render
    thumb.alt = ""
    link.append(make("span",num(i+1),"num"),thumb,make("span",item.title,"name"))
    link.onclick = e => {
      if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return
      e.preventDefault()
      go(i)
    }
    catalog.append(link)
  })
  el("next").onclick = () => go(active+1)
  el("prev").onclick = () => go(active-1)
  window.addEventListener("hashchange",fromURL)
  window.addEventListener("keydown", e => {
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey || e.target.matches("input,canvas")) return
    if (box.open) {
      if (["=","+"].includes(e.key)) zoom(scale*1.5)
      if (e.key === "-") zoom(scale/1.5)
    } else if (items.length > 1 && ["ArrowRight","ArrowLeft"].includes(e.key)) {
      e.preventDefault()
      go(active+(e.key==="ArrowRight" ? 1 : -1))
    }
  })
  el("exhibition").hidden = false
  fromURL()
})()
