"""Fit Touring's editable Series II coach-door interiors, in memory only.

Rear trim follows the two doors in Rolls-Royce P90462865. The direction of
the grilles is checked against the latch and hinge edges in Chicago Motor
Cars #21352, frames 33, 44 and 46–50. Both tweeters are toward the nose.
The front and rear switch banks face opposite ends of the car. The four-seat
car keeps Touring's custom upholstery and original locks, hinges and glass.
Dimensions are visual design choices in millimetres, not machining data.
"""


def _fit():
    import math
    from math import cos, sin, pi, tau
    import bpy
    import bmesh

    objects = bpy.context.scene.objects
    materials = bpy.data.materials
    codes = ('FL', 'RL', 'FR', 'RR')

    def numbered(name, index):
        return objects[name + ('.%03d' % index if index else '')]

    if 'Coach / Kick pad FL' in objects or 'Coach / Turned silver' in materials:
        raise ValueError('Coach door trims already fitted')
    for j, code in enumerate(codes):
        hinge = objects['Hinge '+code]
        panel = objects['Wood panel '+code]
        if panel.parent != hinge or panel.active_material.name != 'Salon / Open pore ash X':
            raise ValueError('Expected Touring door trim: '+code)
        for part in range(2):
            plate = numbered('Perforated metal', 2*j+part)
            expected = (-295.24 if code[0]=='F' else 713.334) + part*109
            if plate.parent != hinge or abs(1000*plate.location.x-expected) > .01:
                raise ValueError('Unexpected speaker layout: '+code)

    chrome = materials['04  |  Polished chromium']
    nickel = materials['06  |  Aluminium arris']
    enamel = materials['09  |  Piano black']
    dark = materials['10  |  Panel gaps']
    skin = materials['Salon / Carbon hide']
    red = materials['Salon / Mulberry hide']
    legend = materials['34  |  Calibrations']

    def turned_silver():
        """Tangential polish and shallow tool marks rotate with each driver."""
        material = nickel.copy()
        material.name = 'Coach / Turned silver'
        nt = material.node_tree
        nodes = nt.nodes
        def node(role, x, y):
            n = nodes.new('ShaderNode'+role)
            n.location = (x,y)
            return n
        link = nt.links.new
        # Retain the existing aluminium conductor's IOR and extinction.
        bsdf = next(n for n in nodes if n.type=='BSDF_METALLIC').inputs
        for n in tuple(nodes):
            if n.type not in ('BSDF_METALLIC', 'OUTPUT_MATERIAL'):
                nodes.remove(n)
        bsdf['Anisotropy'].default_value = .79
        tangent = node('Tangent', -520, -400)
        tangent.direction_type = 'RADIAL'
        tangent.axis = 'Y'
        link(tangent.outputs[0], bsdf['Tangent'])
        position = node('TexCoord', -1260, 380)
        wave = node('TexWave', -1030, 380)
        wave.wave_type = 'RINGS'
        wave.rings_direction = 'Y'
        wave.inputs['Scale'].default_value = 880.
        link(position.outputs['Object'],wave.inputs['Vector'])
        rough = node('Math', -525, 440)
        rough.operation = 'MULTIPLY_ADD'
        rough.inputs[1].default_value = .089
        rough.inputs[2].default_value = .34
        link(wave.outputs['Fac'], rough.inputs[0])
        link(rough.outputs[0], bsdf['Roughness'])
        bump = node('Bump', -520, 90)
        bump.inputs['Distance'].default_value = .000006
        bump.inputs['Strength'].default_value = .15
        link(wave.outputs['Fac'], bump.inputs['Height'])
        link(bump.outputs[0], bsdf['Normal'])
        return material

    silver = turned_silver()
    # Keep the original colour and a restrained glow along the four door edges.
    # Isolate this setting from the other uses of the cabin lighting material.
    guide = materials['33  |  Warm light'].copy()
    guide.name = 'Coach / Guide fibre'
    led = next(n for n in guide.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    led.inputs['Emission Strength'].default_value = .24
    led.inputs['Base Color'].default_value = (.16,.113,.075,1.)
    ash = materials['Salon / Open pore ash X'].copy()
    ash.name = 'Coach / Quartered black ash'
    for n in ash.node_tree.nodes:
        if n.type=='VALTORGB':
            a,b = n.color_ramp.elements
            a.position, b.position = .385, .656
            a.color, b.color = (.005,.0039,.0035,1), (.085,.068,.058,1)
        elif n.type=='VECT_MATH' and n.operation=='MULTIPLY':
            n.inputs[1].default_value = (2.65,45,69)

    def cover(obj, material):
        obj.material_slots[0].link = 'OBJECT'
        obj.active_material = material

    def own_data(obj):
        if obj.data.users>1:
            obj.data = obj.data.copy()
        return obj.data

    def outline(w,h,r,steps=12):
        r = min(r, .499*w, .499*h)
        for quadrant, (a,b) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            cx, cz = a*(.5*w-r), b*(.5*h-r)
            for i in range(steps+1):
                t = (quadrant+i/steps)*pi/2
                yield cx+r*cos(t), cz+r*sin(t)

    def solid(part, material, rows, origin, loop=False):
        """Single, outward closed shell. Profile ends use convex triangle fans."""
        if isinstance(part, str):
            name = 'Coach / '+part+' '+code
            mesh = bpy.data.meshes.new(name)
            mesh.materials.append(material)
            obj = bpy.data.objects.new(name,mesh)
            panel.users_collection[0].objects.link(obj)
            obj.parent = panel.parent
            obj.matrix_parent_inverse = panel.matrix_parent_inverse.copy()
        else:
            obj = part
            mesh = own_data(obj)
            mesh.clear_geometry()
            for mod in tuple(obj.modifiers):
                if mod.type=='BEVEL':
                    obj.modifiers.remove(mod)
            cover(obj,material)
        # The Touring rig uses the rest-pose translation as the parent inverse.
        # All modelling takes place in its closed coordinate frame, even when open.
        ox,oy,oz = origin
        obj.location = (.001*ox,.001*side*oy,.001*oz)
        obj.rotation_euler = (0,0,0)
        obj.scale = (1,1,1)
        width = len(rows[0])
        if any(len(row)!=width for row in rows):
            raise ValueError('Different hoop resolutions on '+obj.name)
        verts = [((x-ox)*.001,side*(y-oy)*.001,(z-oz)*.001)
                 for row in rows for x,y,z in row]
        faces = []
        for i in range(len(rows) if loop else len(rows)-1):
            a,b = i*width, ((i+1)%len(rows))*width
            for j in range(width):
                k = (j+1)%width
                faces.append((a+j,a+k,b+k,b+j))
        if not loop:
            for offset,sign in ((0,-1),((len(rows)-1)*width,1)):
                middle = [math.fsum(axis)/width for axis in zip(*verts[offset:offset+width])]
                index = len(verts)
                verts.append(middle)
                for j in range(width):
                    faces.append((index,offset+j,offset+(j+sign)%width))
        mesh.from_pydata(verts,[],faces)
        mesh.update()
        bm = bmesh.new()
        bm.from_mesh(mesh)
        if bm.calc_volume(signed=True)<0:
            mesh.flip_normals()
        bm.free()
        for polygon in mesh.polygons:
            polygon.use_smooth = polygon.loop_total==4
        mesh.update()
        return obj

    def plaque(obj, material, centre, size, r, bevel, top=False):
        x,y,z = centre
        width,d,h = size
        if top:
            d,h = h,d
        f = min(bevel,r*.94,d*.485)
        rows=[]
        for edge in (-1,1):
            for i in range(7):
                a = (6-i if edge<0 else i)*pi/12
                inset = f*(1-cos(a))
                depth = edge*(.5*d-f+f*sin(a))
                xy = outline(width-2*inset,h-2*inset,r-inset)
                rows.append([(x+u,y+v,z+depth) if top else (x+u,y+depth,z+v) for u,v in xy])
        return solid(obj,material,rows,centre)

    def turn(obj, material, centre, profile, top=False, loop=False, flutes=0):
        x,y,z = centre
        resolution = 4*flutes if flutes else 144
        rows=[]
        for radius,depth in profile:
            row=[]
            for i in range(resolution):
                a = tau*i/resolution
                r = radius + (.12*cos(flutes*a) if flutes and radius>17 else 0.)
                u,v = r*cos(a),r*sin(a)
                row.append((x+u,y+v,z+depth) if top else (x+u,y+depth,z+v))
            rows.append(row)
        return solid(obj,material,rows,centre,loop)

    def cord(part, material, path, radius, cyclic=False):
        if isinstance(part,str):
            name='Coach / '+part+' '+code
            data=bpy.data.curves.new(name,'CURVE')
            data.materials.append(material)
            obj=bpy.data.objects.new(name,data)
            panel.users_collection[0].objects.link(obj)
            obj.parent=panel.parent
            obj.matrix_parent_inverse=panel.matrix_parent_inverse.copy()
        else:
            obj=part
            data=own_data(obj)
            data.splines.clear()
            cover(obj,material)
        data.dimensions='3D'
        data.bevel_depth=radius*.001
        data.bevel_resolution=4
        data.use_fill_caps=True
        sp=data.splines.new('POLY')
        sp.use_cyclic_u=cyclic
        sp.points.add(len(path)-1)
        ox,oy,oz=path[0]
        obj.location=(ox*.001,side*oy*.001,oz*.001)
        for p,(x,y,z) in zip(sp.points,path):
            p.co=((x-ox)*.001,side*(y-oy)*.001,(z-oz)*.001,1)
        return obj

    def grip():
        # The reveal and its bowl are separate castings. The hand goes behind the
        # centre of the lever. Only the hinge end reaches the mounting wall.
        x = -606.5 if front else 636.204
        direction = 1 if front else -1
        z = 886
        lip = [(197,99,26,743.8),(198,100,26.5,741.6),(196,98,25,736),
               (192,94,23,722),(191.3,93.3,23,720.8),(190,92,22.5,719.8),
               (188,90,21.5,719.1),(185.5,87.5,20.25,718.9),(182,84,19,719.3),
               (179,81,17.5,720.2),(177,79,16.5,721.8),(175.5,77.5,16,724.2),
               (174,76,15.5,736.4),(174,76,15.5,743.8)]
        def casting(obj,material,profile,closed=False):
            rows = [[(x+u+direction*.055*v,q,z+v) for u,v in outline(w,h,r,22)] for w,h,r,q in profile]
            solid(obj,material,rows,(x,731,z),closed)
        casting(part('Handle frame'),chrome,lip,True)
        bowl = [(181,83,18,744),(181,83,18,722.5),(178,80,17.4,721.7),
                (175.5,77.5,16,721.6),(173,75,15.8,721.85),(169,71,15,722.6),
                (164,66,15,724.2),(159,61,14,726.7),(152,55,14,730.2),
                (144,49,14,733.5),(134,43,14,736),(119,35,13,738.1),
                (99,26,11,739.35),(77,18,8,739.9),(48,10,4,740.13)]
        casting(part('Finger well'),chrome,bowl)
        rows=[]
        for j in range(97):
            a = pi*j/96
            u = -71*cos(a)
            # A gentler heel blends into the cup. The free tip rolls off rapidly.
            end = max(0.,(abs(u)-58.)/13.)
            scale = math.sqrt(1-.967*end**2)
            blend = min(1,max(0,(-direction*u-21)/48))
            blend = blend*blend*(3-2*blend)
            q = 696.7+32.7*blend+1.7*(u/71)**2
            row=[]
            for i in range(224):
                t = tau*i/224
                def section(v):
                    return math.copysign(abs(v)**.73,v)
                depth = q+(9.5+3.35*blend)*scale*section(cos(t))
                v = 14*scale*(1-.15*(u/71)**2)*section(sin(t))
                row.append((x+u*cos(.038)-v*sin(.038),depth,z+5+u*sin(.038)+v*cos(.038)))
            rows.append(row)
        solid(part('Door latch'),chrome,rows,(x,702,z+5))
        plaque(part('Lock'),nickel,(x+39*direction,729,z-22),(31,20,11),5.4,2.1)
        plaque(part('Lock lamp'),enamel,(x+39*direction,718.8,z-22),(20,1.9,5.5),2.6,.8)

    def speakers():
        for k in (0,1):
            j=2*index+k
            for name in ('Bespoke Audio','Metal grille','Perforated metal','Dust cap',
                         'Speaker rim','Grille shadow'):
                obj=numbered(name,j)
                # Translation only. Plate, lining and housing share the same millimetre
                # offset, keeping the installed bore and land pattern unmirrored.
                dx = (-519,-737) if front else (-278,-496)
                obj.location.x += .001*dx[k]
            plate=numbered('Perforated metal',j)
            cover(plate,silver)
            x,y,z=plate.location*1000
            y*=side
            # Keep the original perforated plate. The shallow centre and outer
            # turning remain inside the unpierced lands on either side of it.
            radius=(67.,39.)[k]
            r=.134*radius
            turn(numbered('Dust cap',j),silver,(x,y,z),
                 [(.96*r,.14),(r,.04),(r,-.19),(.986*r,-.277),(.941*r,-.315),
                  (.887*r,-.345),(.718*r,-.366),(.315*r,-.374)])
            turn('Bright turning '+str(k+1),chrome,(x,y,z),
                 [(radius*u,v) for u,v in ((.847,.16),(.847,-.04),(.85,-.19),
                  (.857,-.25),(.87,-.28),(.876,-.24),(.88,-.12),(.88,.16))],loop=True)
            # The old 58-segment inner lip grazed the outer row of the small
            # driver although all five standard bore probes still saw daylight.
            a = .838*radius
            cord(numbered('Grille shadow',j),materials['08  |  Burnished titanium'],
                 [(x+a*cos(tau*i/192),y-.015,z+a*sin(tau*i/192)) for i in range(192)],
                 (.31,.28)[k],True)
            rim=numbered('Speaker rim',j)
            radius *= .943
            cord(rim,chrome,[(x+radius*cos(tau*i/160),y+.55,z+radius*sin(tau*i/160))
                             for i in range(160)],1.85,True)

    def veneer():
        cover(panel,ash)
        cover(part('Cabin light'),guide)
        # Carry the same long grain under the projecting elbow rail. The upper
        # rolled corner stays put. The lower edge binding follows its own roll.
        mesh=own_data(panel)
        for v in mesh.vertices:
            if v.co.z<0:
                v.co.z-=.138
        mesh.update()
        part('Veneer edge').location.z-=.138

    def pockets():
        # Make room for a leather kick panel at the front. Carry both thread
        # ends, midpoint and welt through the identical pocket transformation.
        if not front:
            return
        for item in (objects['Map pocket '+code],objects['Pocket throat '+code],
                     part('Pocket fell'),part('Pocket seam')):
            item.location.x = -.052+(item.location.x+.052)*.8
            data = own_data(item)
            if item.type=='MESH':
                for v in data.vertices:
                    v.co.x*=.8
            else:
                for sp in data.splines:
                    for p in sp.points:
                        p.co.x*=.8
            data.update_tag()
        plaque('Kick pad',skin,(-937,733,485),(178,64,202),40,17)
        for k in range(3):
            plaque('Bright strip '+str(k+1),nickel,(-937,700,551-34*k),(135,7,7),3.45,2.3)

    def controls():
        arm=objects['Armrest insert '+code]
        elbow=objects['Elbow pad '+code]
        # The standard rear card runs from X=146 to X=1003. Carry the actual
        # stitched pad as a rigid unit when moving it toward the B-pillar.
        shift = 0 if front else 1.149-2*arm.location.x
        for obj in (arm,part('Armrest welt'),part('Armrest saddle stitching')):
            obj.location.x += shift
            obj.location.z += .058
        if not front:
            elbow.location.x=1.149-elbow.location.x
        elbow.location.z+=.058
        # The outer return is seated in both the elbow leather and the veneer.
        x, width = (-775,310) if front else (766,238)
        plaque(part('Switch surround'),enamel,(x,716,795),(width,78,16),19,5,True)
        cord('Switch fillet',nickel,[(x+u,712+v,802.97)
              for u,v in outline(width-13,56,12)],.76,True)
        panel_x = 1000*arm.location.x
        plaque(part('Finger recess'),red,(panel_x,712,803.4),
               (423 if front else 324,52,5.3),21,2.45,True)
        for k in range(3):
            j=3*index+k
            tab=numbered('Memory',j)
            label=numbered('Memory preset',j)
            if not front:
                # Maintain the original numeral order on each side.
                tab.location.x += .32136
                label.location.x += .32136
            tab.location.z+=.058
            label.location.z+=.058
            label.location.y = side*.68896
        tab_x=-748.42 if front else 735.18
        plaque('Preset surround',chrome,(tab_x,692,736),(145,4.8,26),11,2)
        plaque('Preset bed',dark,(tab_x,690.55,736),(141,2.3,22),9,1)
        sticks=(-822,-761,-690) if front else (835,761)
        for k,px in enumerate(sticks):
            j=(0,3,5,8)[index]+k
            broad = front and k<2
            w = 47 if broad else 31
            length = 34 if broad else 27
            q = 709
            plaque(numbered('Switch',j),dark,(px,q,803.2),(w+6,length+5,4),8,1.9,True)
            plaque(numbered('Window lift',j),chrome,(px,q,807.8),(w,length,9),7,3.2,True)
            plaque('Thumb stop '+str(k+1),enamel,(px+2,q,812.14),(w-15,length-10,1.85),5,.8,True)
            cord(numbered('Switch symbol',j),legend,
                 [(px+2+u+.25*v,q+v,813.04)for u,v in outline(11,7,1.6,6)],.43,True)
        dx = -893 if front else 688
        dy = 712
        turn(part('Seat position dial'),chrome,(dx,dy,803),
             [(19,-2),(21,-.5),(21,.6),(20,1.7),(19,2.2),(19,7.5),
              (18.6,8.2),(17.5,8.6),(16.5,8.7)],top=True,flutes=60)
        turn(part('Dial pad'),enamel,(dx,dy,811),
             [(15,.1),(16.5,.3),(16.5,1.25),(16,1.9),(14.5,2.2),(11,2.5)],top=True)
        if front:
            turn('Mirror stem',chrome,(dx,dy,813),
                 [(6,-.2),(6,.6),(5,1.8),(4.3,2.7),(4.1,11),(4.8,12),
                  (6,13),(7.5,14),(8.3,16),(8.6,19),(8.15,21.5),
                  (6.8,23.4),(4.2,25.1),(1,25.9)],top=True)
        else:
            arc=[pi*(.10+i*.8/54) for i in range(55)]
            cord('Ruby arc',materials['17  |  Garnet taillight'],
                 [(dx+12*cos(t),dy+12*sin(t),813.36) for t in arc],.78)
            turn('Dial centre',nickel,(dx,dy,813),[(8,0),(8,.6),(7.6,1),(6,1.2)],top=True)

    for index,code in enumerate(codes):
        front = code[0]=='F'
        side = -1 if code[1]=='L' else 1
        panel = objects['Wood panel '+code]
        def part(name):
            return numbered(name,index)
        veneer()
        grip()
        speakers()
        controls()
        pockets()
    bpy.context.view_layer.update()


if __name__ == '__main__':
    _fit()
