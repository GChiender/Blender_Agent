# 纯铜在含氧盐水中的平衡计算

**同样投入 2.8452 µg Cu/cm²，改变气体或盐的浓度，稳定固相就会改变。** 在这里选用的热力学数据和候选矿相内，1 mmol/kg NaCl 水层接触 0.00042 atm CO₂ 时，平衡固相为氧化铜。只将 CO₂ 分压提高到 0.01 atm，平衡固相变为孔雀石。24 小时只用于规定铜进料。算例没有测量铜章，也没有预测这些固相在一天内能长成多少。

## 四组可对照的结果

下表都取等效电流密度 0.1 µA/cm²、25 °C、氧分压 0.20946 atm。盐以每千克初始水计，溶解铜以每千克平衡后水计。末列包含矿物中的氧、氢、碳或氯，**不得把矿物总质量直接当作铜损失量**。

| CO₂ 分压 / atm | NaCl / mmol·kg⁻¹ | pH | 溶解总铜 / µmol·kg⁻¹ | 进入固相的铜 / % | 平衡矿物总质量 / µg·cm⁻² |
| ---: | ---: | ---: | ---: | ---: | --- |
| 0.00042 | 1 | 6.394 | 9.040 | 97.98 | CuO 3.4896 |
| 0.00042 | 100 | 6.782 | 4.214 | 99.06 | CuO 2.8316 和氯铜矿 0.9348 |
| 0.01000 | 1 | 5.891 | 64.228 | 85.65 | 孔雀石 4.2400 |
| 0.01000 | 100 | 6.134 | 32.512 | 92.74 | 氯铜矿 4.4338 |

第一行进料中的 0.05744 µg Cu/cm² 留在水中，2.78774 µg Cu/cm² 进入 CuO。溶解总铜中，游离 Cu²⁺ 为 7.8251 µmol/kg，水溶态 Cu(OH)₂ 为 0.8707 µmol/kg，CuOH⁺ 为 0.1745 µmol/kg。其余包括碳酸根、碳酸氢根和氯配合物等。NaCl 增到 100 mmol/kg 后，CuCl⁺ 从 0.0183 升至 0.3058 µmol/kg。加盐同时改变了氯活度、离子强度和固相组合，不能据此推出腐蚀速度随氯浓度的变化。

## 如何得到这些数字

按面积 1 cm²、水层厚 1.0 mm、每 cm³ 约含 1 g 水计，初始溶剂质量为 0.1 g，即 10⁻⁴ kg。假设净阳极电荷全部按 Cu → Cu²⁺ + 2e⁻ 折算，面积为 A，电流密度 j 用 A/cm²，湿润时间 t 为 86400 s。进料物质的量 n = jAt/(2F)。取 [NIST CODATA 法拉第常数](https://physics.nist.gov/cuu/pdf/JPCRD2022CODATA.pdf#page=44) F = 96485.33212331 C/mol，铜摩尔质量按 [CIAAW 原子量表](https://ciaaw.org/abridged-atomic-weights.htm) 取 63.546 g/mol。

| j / µA·cm⁻² | 电荷 / C | 铜进料 / mol·kg⁻¹ 初始水 | 铜进料 / µg·cm⁻² |
| ---: | ---: | ---: | ---: |
| 0.01 | 0.000864 | 4.47736449×10⁻⁵ | 0.284519 |
| 0.1 | 0.00864 | 4.47736449×10⁻⁴ | 2.845186 |
| 1 | 0.0864 | 4.47736449×10⁻³ | 28.451860 |

每档进料搭配 0.1、1、10、100 mmol/kg 四档 NaCl 和两种 CO₂ 分压，共 24 组。0.01 atm 是特设的富 CO₂ 对照。初始水只加入等物质的量的 Na⁺ 和 Cl⁻，无附加碱度。输入中的 `pH 7 charge` 让初始溶液电中性，反应后的 pH 和 pe 由平衡求出。

[REACTION](https://water.usgs.gov/water-resources/software/PHREEQC/documentation/phreeqc3-html/phreeqc3-40.htm) 一次投入固定量的中性 CuMetal，避免为加入 Cu²⁺ 而人为增加氯。铜金属不作为无限供给的平衡相。氧化还原由溶液和气相耦合求解，容许 Cu(I) 与 Cu(II) 分配。[EQUILIBRIUM_PHASES](https://water.usgs.gov/water-resources/software/PHREEQC/documentation/phreeqc3-html/phreeqc3-13.htm) 以 log₁₀ 分压约束 O₂、CO₂，每种气体预留 10 mol/kg 初始水，所有计算均有剩余。气体净变化包含初始盐水吸收气体的量。

每组以同一配方独立求解两次。饱和指数 SI = log₁₀(IAP/K)，IAP 是按溶解反应计算的离子活度积。以 CuO + 2H⁺ ⇌ Cu²⁺ + H₂O 为例，25 °C 时 SI = log₁₀ a(Cu²⁺) + log₁₀ a(H₂O) + 2pH − 7.62。

- `aq` 只开放气体和水相。SI > 0 表示对该固相过饱和。上表第一行在此约束下 pH 为 7.329，CuO、孔雀石、氯铜矿的 SI 分别为 +2.566、+4.026、+2.687。
- `eq` 允许九种矿物从零存量竞争析出。第一行对应的 SI 变为 0、−1.107、−1.510。直接选择初始 SI 最大的矿物会误判。两种约束没有先后时间含义。

候选固相为 Tenorite（CuO）、Malachite（孔雀石）、Azurite（蓝铜矿）、Atacamite（氯铜矿，Cu₂(OH)₃Cl）、Cuprite（赤铜矿）、Nantokite（CuCl）、Cu(OH)₂、CuCO₃ 和 Melanothallite（CuCl₂）。物种、反应和常数取自 [PHREEQC 3.8.6 的 wateq4f.dat](https://github.com/phreeqc-dev/phreeqc3/blob/v3.8.6/database/wateq4f.dat#L2404-L2499)，本地副本与随包文件逐字节一致。

**适用范围**　这里假定水层均匀、气液充分平衡。未描述成核、钝化、分层缺氧、干湿循环、传质、合金组分或固体黏附。充分供氧下未析出 Cu₂O，不能排除真实金属界面出现 Cu₂O。高盐结果取决于活度模型和物种数据，见 [USGS 的模型局限说明](https://wwwbrr.cr.usgs.gov/projects/GWC_coupled/phreeqc/html/final-4.html)。这些结果不能鉴定实物锈层，也不能直接换算覆盖率、颜色或厚度。

## 数据与复算

所有表按 `case_id` 对应。示例 `C00420_Cl0010_J010` 表示表中第一行。物种和矿相表还需区分 `mode`。

| 文件 | 内容 |
| --- | --- |
| [inputs.csv](inputs.csv) | 24 组边界、面积、湿润时间、电荷、铜进料及单位换算 |
| [results.csv](results.csv) | 24 组 eq 结果。Cu_feed_ug_cm2、Cu_aq_ug_cm2、Cu_solid_ug_cm2 均按元素铜计。Cu_balance_error_ug_cm2 = 水相铜 + 固相铜 − 进料铜，Cu_balance_rel 为该误差除以进料铜。矿物名称结尾的质量列为完整矿物质量 |
| [species.csv](species.csv) | 768 行，16 种含铜水溶物种。mol_kgw 按物种计，Cu_pct_dissolved 以铜原子数加权，双核配合物计两份铜 |
| [phases.csv](phases.csv) | 432 行，9 种固相的 SI、每千克初始水的摩尔数、每平方厘米矿物总质量和其中的铜质量 |
| [states.csv](states.csv) | 48 组 [SELECTED_OUTPUT](https://water.usgs.gov/water-resources/software/PHREEQC/documentation/phreeqc3-html/phreeqc3-45.htm) 终态，包括 pH、pe、活度对数、平衡后的水质量和固气相转移量。d_O2(g) 和 d_CO2(g) 为负表示气库向体系供给 |
| [decks](decks) 与 [wateq4f.dat](wateq4f.dat) | 48 份独立 PHREEQC 输入，均按 1 kg 初始水归一。可用上述数据库分别运行 |
| [checks.json](checks.json) | 各项最大绝对偏差、阈值、版本、脚本与数据的 SHA-256 |

以下步骤从本目录运行，复算会更新同名结果，建议使用副本。感谢美国地质调查局（USGS）、[PHREEQC 3 作者 Parkhurst 与 Appelo](https://pubs.usgs.gov/tm/06/a43/) 和 [WATEQ4F 作者 Ball 与 Nordstrom](https://pubs.usgs.gov/of/1991/0183/report.pdf)。随附原版数据库未改动，详见 [USGS 权利声明](USGS-NOTICE.txt)、[原始发行版](https://water.usgs.gov/water-resources/software/PHREEQC/phreeqc-3.8.6-17100.tar.gz)和[上游数据库](https://github.com/phreeqc-dev/phreeqc3/blob/74cdaf00f90b15b7a5bbc03f405eb2f8129aacf1/database/wateq4f.dat)。

重建环境使用 Linux x86_64、CPython 3.12 和 [requirements.txt](requirements.txt) 中锁定的 [phreeqc 1.1.1](https://pypi.org/project/phreeqc/1.1.1/) 安装包。已测 Python 3.12.16，求解器报告 [PHREEQC 3.8.6-17100](https://www.usgs.gov/software/phreeqc-version-3)。下列安装步骤需要访问 PyPI 或使用对应离线轮包。

```bash
python3.12 -m venv .chem-venv
PY=.chem-venv/bin/python
"$PY" -m pip install --require-hashes -r requirements.txt
"$PY" -B run.py
"$PY" -B verify.py
```

[verify.py](verify.py) 核对进料、物种汇总、铜钠氯碳守恒、耗氧电子当量、电荷、气体约束和相平衡，用活度复算三种 SI，并以 10⁻⁴ kg 水直接重跑 48 次。与 [run.py](run.py) 归一化结果对照，最大 pH 差为 2.21×10⁻¹² 以内。24 组 eq 铜守恒误差的最大绝对值为 7.03×10⁻¹³ µg/cm²，最大相对误差为 2.47×10⁻¹³。数值闭合仅检验模型内部的一致性。
