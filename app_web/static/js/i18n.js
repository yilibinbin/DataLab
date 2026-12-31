/**
 * DataLab Web Complete i18n Module
 * Full multilingual support for all pages and components
 */

(function() {
  'use strict';

  // Complete translation dictionaries
  const translations = {
    zh: {
      // Streaming computation
      'stream.stage.queued': '排队等待计算',
      'stream.stage.computing': '计算中',
      'stream.stage.latex': '生成 LaTeX',
      'stream.stage.plots': '生成图表',
      'stream.stage.pdf': '生成 PDF',
      'stream.stage.rendering': '生成页面',
      'stream.elapsed': '已用时间',
      'stream.cancel': '取消',
      'stream.cancelled': '已取消',
      'stream.connectionLost': '进度连接中断，计算状态未知。',
      'stream.resubmit': '重新提交',

      // Workbench empty state
      'workbench.emptyAria': '结果预览',
      'workbench.emptyTitle': '等待计算结果',
      'workbench.emptyHint': '在左侧配置数据与方法后点击提交，此处将实时显示结果表、诊断指标、图像与 LaTeX 导出。',
      'workbench.emptyStep1': '粘贴或上传数据',
      'workbench.emptyStep2': '选择方法与精度',
      'workbench.emptyStep3': '运行并导出 LaTeX',

      // Collaboration
      'collab.open': '协作',
      'collab.close': '关闭',
      'collab.name': '显示名',
      'collab.create': '创建会话',
      'collab.join': '加入会话',
      'collab.leave': '离开',
      'collab.link': '分享链接（持有者可读写）',
      'collab.copy': '复制链接',
      'collab.participants': '参与者',
      'collab.connected': '已连接',
      'collab.disconnected': '已断开连接',
      'collab.joined': '参与者加入：',
      'collab.left': '参与者离开：',
      'collab.error': '协作请求失败，请重试。',
      'collab.copied': '链接已复制。',
      'collab.copyFailed': '复制失败，请手动复制链接。',
      'collab.nameRequired': '请先输入显示名。',
      'collab.invited': '收到协作邀请，请输入显示名后加入。',
      'collab.invalidLink': '协作链接无效。',
      'collab.tooLarge': '同步数据过大（补丁上限 64 KiB，共享状态上限 512 KiB）。',
      'collab.stateError': '协作操作失败（授权失效或数据过大）。',

      // Navigation
      'nav.extrapolation': '序列外推',
      'nav.uncertainty': '误差传递',
      'nav.fitting': '拟合',
      'nav.statistics': '统计',
      'nav.rootSolving': '求根',
      'nav.docs': '文档',
      'nav.docsTitle': '查看文档',

      // Brand
      'brand.subtitle': '高精度外推与误差分析工具',

      // Aria labels
      'aria.langToggle': '语言切换',
      'aria.themeToggle': '切换主题',

      // Footer
      'footer.version': 'DataLab Web - 版本',
      'footer.deployHint': '生产环境部署请参考',
      'footer.docsLink': '使用与技术文档',
      'footer.deployHintSuffix': '。',

      // Documentation page
      'docs.title': '文档',
      'docs.subtitle': 'DataLab Web 使用指南与技术文档',
      'docs.backToHome': '返回主页',
      'docs.fullDocSite': '完整文档站（MkDocs）',
      'docs.tableOfContents': '目录',
      'docs.previous': '上一页',
      'docs.next': '下一页',

      // Common buttons
      'btn.submit': '提交',
      'btn.run': '运行',
      'btn.download': '下载',
      'btn.downloadCSV': '下载 CSV',
      'btn.downloadCSVDisplayed': '按显示格式导出',
      'btn.downloadPDF': '下载 PDF',
      'btn.generate': '生成',
      'btn.calculate': '计算',
      'btn.reset': '重置',
      'btn.export': '导出',

      // Common labels
      'label.dataInput': '数据输入',
      'label.parameters': '参数',
      'label.results': '结果',
      'label.value': '值',
      'label.latex': 'LaTeX',
      'label.plot': '图表',
      'label.uncertainty': '不确定度',
      'label.optional': '可选',
      'label.required': '必填',
      'label.method': '方法',
      'label.rows': '行数',
      'label.points': '点数',
      'label.default': '默认',
      'label.latexTable': 'LaTeX 表格',
      'label.pdfFallback': '若预览不可用，请下载 PDF 查看。',
      'label.tableCaption': '表格标题',
      'label.pdfPreviewTitle': 'PDF 预览',
      'feedback.copyFailed': '复制失败：浏览器未允许访问剪贴板。代码已选中，请按 Ctrl+C（Mac 上为 ⌘C）手动复制。',
      'feedback.pdfPreviewFailed': 'PDF 预览加载失败，请使用上方的“下载 PDF”在系统中查看。',

      // Common checkboxes
      'checkbox.useFile': '使用文件输入',
      'checkbox.useDcolumn': '使用 dcolumn 对齐数值',
      'checkbox.useCaption': '使用标题',
      'checkbox.compilePDF': '尝试编译 PDF 并提供下载',
      'checkbox.generatePlots': '生成图片',
      'checkbox.useScientific': '使用科学计数法显示结果',

      // Common placeholders
      'placeholder.pasteData': '粘贴数据文本',
      'placeholder.uploadFile': '上传 UTF-8 文本文件',
      'placeholder.optionalCaption': '可选标题',
      'placeholder.latexEngine': 'pdflatex 或 xelatex 路径',

      // Common hints
      'hint.mpPrecision': '影响计算精度；留空使用默认',
      'hint.uploadUTF8': '仅支持 UTF-8 编码的文本文件',
      'hint.dataFormat': '首行表头，后续行为数据，列之间用空格或制表符分隔',

      // Extrapolation page (index.html)
      'extrap.eyebrow': '序列外推 · 高精度后处理',
      'extrap.title': '在浏览器中完成外推、误差传递、拟合与 LaTeX 生成。',
      'extrap.subtitle': '贴上多列数据，选择算法，即时得到外推结果与可复制的 LaTeX 表格/公式，适用于高精度数值外推、误差分析与理论计算后处理。',
      'extrap.chip1': '幂律 / 序列加速 / 自定义公式',
      'extrap.chip2': '误差传递 & 统计',
      'extrap.chip3': '一键 LaTeX 导出',
      'extrap.sectionData': '数据输入',
      'extrap.dataLabel': '多列外推数据',
      'extrap.dataHint': '首行作为表头，后续每行一组数据。',
      'extrap.pasteLabel': '粘贴数据文本',
      'extrap.dataExample': '示例格式：<code>A B C</code> 作为表头；数值可用空格或制表符分隔。',
      'extrap.uploadLabel': '上传 UTF-8 文本文件',
      'extrap.sectionMethod': '外推方法与参数',
      'extrap.methodLabel': '外推方法',
      'extrap.methodHint': '选择外推算法及其专用参数。',
      'extrap.methodPowerLaw': '幂律外推（三点）',
      'extrap.methodRichardson': 'Richardson 序列加速',
      'extrap.methodShanks': 'Shanks 变换 / Wynn ε',
      'extrap.methodLevinU': 'Levin u-transform',
      'extrap.methodCustom': '自定义公式 (A,B,C)',
      'extrap.methodQuadratic': '默认三点公式',
      'extrap.refColumnLabel': '参考列（用于 σ）',
      'extrap.refColumnModeAria': '参考列模式',
      'extrap.refColumnModeManual': '手动输入',
      'extrap.refColumnAutoMaxDiff': '最大差异列',
      'extrap.refColumnPlaceholder': '默认第 3 列',
      'extrap.refColumnHint': '可填表头名或列序号（1 开始），用于计算 |E∞-参考值|；或选择「最大差异列」自动选择差异最大的参考列。',
      'extrap.formulaLabel': '自定义外推公式',
      'extrap.formulaPlaceholder': '如 (C - B)^2/(B - A) + C',
      'extrap.formulaHint': '使用 A/B/C 或 x1/x2/x3 表示列；支持 Sin[x]/Cos[x]/Log[x]/Exp[x]/Sqrt[x]/Abs[x]',
      'extrap.sectionPrecision': '数值精度与 LaTeX 输出',
      'extrap.precisionHint': '精度控制和排版参数',
      'extrap.mpPrecisionLabel': '多精度 mp.dps（可选）',
      'extrap.latexPrecisionLabel': 'LaTeX 数值精度（有效位数）',
      'extrap.resultDigitsLabel': '结果不确定度有效位数',
      'extrap.captionLabel': '表格标题',
      'extrap.latexEngineLabel': 'LaTeX 引擎（可选）',
      'extrap.customFormulaLabel': '自定义公式',
      'extrap.customFormulaPlaceholder': '如 (C - B)^2/(B - A) + C 或 Exp[-x1]*Sin[x2]',
      'extrap.customFormulaHint': '使用与误差传递一致的公式解析：支持 Sin[x], Cos[x], Log[x], Exp[x], Sqrt[x]，可用 A/B/C、表头名或 x1/x2 别名。',
      'extrap.functionHelpBtn': '函数提示',
      'extrap.levinVariantLabel': 'Levin 变体',
      'extrap.levinVariantPlaceholder': 'u',
      'extrap.powerLawParamsLabel': '幂律外推参数',
      'extrap.powerExponentLabel': '固定幂指数 p（可空）',
      'extrap.powerExponentPlaceholder': '自动求解 p',
      'extrap.powerSeedLabel': 'p 初值',
      'extrap.powerSeedPlaceholder': '1.0',
      'extrap.powerSeedGuessesLabel': 'p 种子列表（可选）',
      'extrap.powerSeedGuessesPlaceholder': '如 0.5, 1, 2, -1',
      'extrap.powerSeedGuessesHint': '逗号或空格分隔；留空使用默认种子。',
      'extrap.precisionHint': '精度控制和排版参数。',
      'extrap.mpPrecisionLabel': '多精度 mp.dps（可选）',
      'extrap.mpPrecisionPlaceholder': '16',
      'extrap.mpPrecisionHint': '幂律/序列加速方法依赖高精度；留空使用默认值。',
      'extrap.resultDigitsLabel': '结果不确定度有效位数',
      'extrap.resultDigitsPlaceholder': '1',
      'extrap.latexPrecisionLabel': 'LaTeX 数值精度（有效位数）',
      'extrap.latexPrecisionPlaceholder': '20',
      'extrap.groupSizeLabel': '分组位数',
      'extrap.captionLabel': 'LaTeX Caption',
      'extrap.latexEngineLabel': 'LaTeX 引擎（可选）',
      'extrap.latexEnginePlaceholder': 'pdflatex 或 xelatex 路径',
      'extrap.btnSubmit': '运行外推并生成 LaTeX',
      'extrap.submitHint': '所有方法均沿用同一套高精度计算内核。',
      'extrap.resultsTitle': '计算结果',
      'extrap.resultsMeta': '方法：{method} · mp.dps: {precision} · 行数：{rows}',
      'extrap.formatControlLabel': '使用科学计数法显示结果',
      'extrap.formatDecimalPlacesLabel': '小数位数',
      'extrap.formatSignificantDigitsLabel': '有效位数',
      'extrap.formatDigitsLabel': '结果保留位数',
      'extrap.warningCount': '提示',
      'extrap.tableHeaderIndex': '#',
      'extrap.tableHeaderValue': '外推值',
      'extrap.tableHeaderUncertainty': '不确定度',
      'extrap.tableHeaderLatex': 'LaTeX格式',
      'extrap.plotsTitle': '外推图表 - 第{index}行',
      'extrap.plotsAlt': '外推趋势图 - 第{index}行',
      'extrap.latexCopyHint': '可直接复制到 .tex。',

      // Error propagation page (error.html)
      'error.eyebrow': '误差传递 / Error propagation',
      'error.title': '在浏览器中对带不确定度的数据执行公式计算，直接得到 σ 传递结果和 LaTeX 表格。',
      'error.subtitle': '支持 1.23(4)[-2] 记号、常数文件与 Mathematica 风格公式输入，自动完成偏导误差合成并生成可复制的 LaTeX 表格。',
      'error.chip1': '数值偏导',
      'error.chip2': 'mpmath 高精度',
      'error.chip3': '常数 + 数据共同传播',
      'error.dataLabel': '带不确定度的数据',
      'error.dataHint': '首行表头，后续行使用 1.23(4)[-2] 记号；括号表示末位不确定度，方括号为 10 的指数。',
      'error.pasteLabel': '粘贴数据文本',
      'error.dataExample': '示例：<code>E1 E2 E3</code> 作为表头；数值可用空格或制表符分隔。',
      'error.uploadLabel': '上传 UTF-8 文本文件',
      'error.formulaLabel': '误差传递公式',
      'error.formulaHint': '函数需使用 Mathematica 风格首字母大写并用中括号：如 <code>Sin[x1]</code>、<code>Log[ALPHA]</code>。',
      'error.formulaPlaceholder': '如 x1*ALPHA + x2/x3 + Sin[x3]',
      'error.formulaHelpBtn': '查看可用函数列表',
      'error.formulaExample': '可直接使用表头名或 x1/x2/x3 别名；常数名需与常数列表一致。',
      'error.methodLabel': '误差传递方法',
      'error.methodHint': '选择 Taylor 展开或 Monte Carlo 抽样；高阶 Taylor 目前支持到 2 阶。',
      'error.methodSelectLabel': '方法',
      'error.methodTaylor': 'Taylor（偏导）',
      'error.methodMonteCarlo': 'Monte Carlo',
      'error.orderLabel': '阶数',
      'error.orderHint': '1 阶：线性；2 阶：包含 Hessian 二阶贡献。',
      'error.mcSamplesLabel': 'MC 样本数',
      'error.mcSamplesHint': '样本越大越稳定，但耗时更长。',
      'error.mcSeedLabel': '随机种子（可选）',
      'error.mcSeedHint': '留空表示随机；填写整数可复现实验结果。',
      'error.constantsLabel': '常数 (可选)',
      'error.constantsHint': '与数据相同的 1.23(4)[-2] 记号，可使用文本或文件输入。',
      'error.enableConstants': '启用常数',
      'error.pasteConstants': '粘贴常数列表',
      'error.constantsExample': '示例：<code>ALPHA 7.2973525693(11)[-3]</code>',
      'error.uploadConstants': '上传常数文件',
      'error.precisionLabel': '数值精度与 LaTeX 输出',
      'error.precisionHint': '精度控制和排版参数。',
      'error.mpPrecisionLabel': '多精度 mp.dps（可选）',
      'error.mpPrecisionHint': '影响偏导与合成 σ 的精度；留空使用默认。',
      'error.latexPrecisionLabel': 'LaTeX 数值精度（有效位数）',
      'error.resultDigitsLabel': '结果不确定度有效位数',
      'error.latexEngineLabel': 'LaTeX 引擎（可选）',
      'error.btnSubmit': '运行误差传递并生成 LaTeX',
      'error.submitHint': '常数与数据的不确定度都会参与偏导合成。',
      'error.resultsTitle': '误差传递结果',
      'error.resultsMeta': 'mp.dps: {precision} · 行数: {rows}',
      'error.tableResult': '结果值',
      'error.tableUncertainty': '不确定度',
      'error.tableLatex': 'LaTeX格式',
      'error.plotLabel': '不确定度贡献分解',
      'error.plotAlt': '不确定度贡献图',

      // Fitting page (fit.html)
      'fit.eyebrow': '显式模型拟合',
      'fit.title': '用现有高精度拟合核心在浏览器里运行显式模型、输出参数和残差图。',
      'fit.subtitle': '粘贴 x,y,(σ) 数据即可运行多项式、倒数幂、Padé、幂律极限或自定义模型，展示模型参数、AIC/BIC/R²、残差与拟合曲线。',
      'fit.chip1': '显式模型',
      'fit.chip2': 'mpmath 精度控制',
      'fit.chip3': '残差/直方图可视化',
      'fit.dataLabel': '拟合数据',
      'fit.dataHint': '首行表头，至少包含 x 和 y，第三列（可选）为 σ。',
      'fit.dataExample': '支持括号不确定度格式: <code>2.1(5)</code> 或 单独sigma列: <code>x y sigma</code>',
      'fit.xColumnLabel': 'x 列名',
      'fit.xColumnPlaceholder': '默认第一列',
      'fit.targetColumnLabel': '目标列 (y)',
      'fit.targetColumnPlaceholder': '默认第二列',
      'fit.sigmaColumnLabel': 'σ 列名（可选，留空则使用 y 括号不确定度）',
      'fit.weightLabel': '统计/系统：',
      'fit.weightCheckbox': '统计误差加权 (sigma)',
      'fit.mcmcRefineCheckbox': 'MCMC 精修（多项式/反幂）',
      'fit.scaleErrorsCheckbox': '按 √χ²_red 缩放参数误差',
      'fit.scaleErrorsTooltip': '仅对加权拟合有效。默认把 σ 当作已知绝对误差（协方差 (JᵀWJ)⁻¹）；勾选后再乘以 χ²/dof。',
      'fit.scaleErrorsHelpBtn': '误差口径说明',
      'fit.modeLabel': '拟合模式',
      'fit.modeCustom': '自定义模型表达式',
      'fit.modePoly': '多项式拟合',
      'fit.modeInverse': '1/x^p 展开',
      'fit.modePade': 'Padé 拟合',
      'fit.modePowerLimit': '幂律极限拟合',
      'fit.modeComparison': '选定拟合比较',
      'fit.modeSelfConsistent': '自洽隐式模型 / Self-consistent',
      'fit.customExprLabel': '自定义模型表达式',
      'fit.customExprPlaceholder': '如 A*x**(-p) + C',
      'fit.customParamsLabel': '参数配置 (JSON)',
      'fit.varMappingLabel': '变量映射 (var: 列名，每行一对，留空默认 x)',
      'fit.implicitEquationLabel': '隐式方程',
      'fit.implicitEquationPlaceholder': '如 A*Exp(-B/x*y)',
      'fit.implicitVariableLabel': '隐式变量',
      'fit.implicitVariablePlaceholder': '如 y',
      'fit.implicitOutputLabel': '输出表达式',
      'fit.implicitOutputPlaceholder': '如 y',
      'fit.implicitParamsLabel': '参数配置 (JSON，可选)',
      'fit.implicitInitialLabel': '初值',
      'fit.implicitToleranceLabel': '收敛容差',
      'fit.implicitMaxIterLabel': '最大迭代次数',
      'fit.polyDegreeLabel': '多项式最高阶',
      'fit.logScaleLabel': '坐标轴对数刻度',
      'fit.logScalePlaceholder': 'x / y / xy，留空为线性',
      'fit.btnSubmit': '运行拟合并生成 LaTeX',
      'fit.submitHint': '支持多项式、倒数幂、Padé、幂律极限和自定义表达式。',
      'fit.resultsTitle': '拟合结果 · 模型：{model}',
      'fit.resultsMeta': 'mp.dps: {precision} · 点数: {points}',
      'fit.paramsLabel': '参数',
      'fit.paramsHint': '含 ± 总不确定度。',
      'fit.paramTable': '参数',
      'fit.valueTable': '值 ± σ',
      'fit.exportParams': '导出拟合结果 CSV',
      'fit.metricsLabel': '指标',
      'fit.metricsHint': 'AIC 选型优先。',
      'fit.plotLabel': '拟合与残差图',
      'fit.plotHint': '使用 Matplotlib 渲染拟合与残差曲线。',
      'fit.summaryLabel': '拟合摘要',
      'fit.summaryHint': '包含模型指标与 AIC/χ²。',
      'fit.latexCopyHint': '可直接复制到 .tex。',
      'fit.sectionMethod': '拟合模式与参数',
      'fit.sectionMethodHint': '选择拟合模式及其专用参数。',
      'fit.powerLimitHint': '使用模板 A*x**(-p)+C，p≥0.1，参数初值沿用内置默认值。',
      'fit.resultsTitlePrefix': '拟合结果 · 模型：',
      'fit.comparisonCandidatesLabel': '选定拟合列表 (JSON)',
      'fit.comparisonCandidatesHint': '只比较这里显式列出的拟合项；顺序按 JSON 列表保留。',
      'fit.comparisonResultsLabel': '选定拟合比较',
      'fit.comparisonResultsHint': '按输入顺序显示每个拟合项的状态和指标。',
      'fit.metricChiSquarePValue': 'χ² p 值',
      'fit.metricMaxStandardizedResidual': '最大标准化残差',
      'fit.correlationsLabel': '参数相关性',
      'fit.correlationsHint': '由协方差导出的相关系数。',
      'fit.correlationsParamI': '参数 i',
      'fit.correlationsParamJ': '参数 j',
      'fit.correlationsValue': '相关系数',
      'fit.residualsLabel': '标准化残差',
      'fit.residualsHint': '按 σ、权重或 RMSE 归一化的残差诊断。',
      'fit.residualsRow': '行',
      'fit.residualsValue': '数值',
      'fit.residualsType': '类型',
      'fit.compareOrder': '序号',
      'fit.compareId': 'ID',
      'fit.compareModel': '模型',
      'fit.compareStatus': '状态',
      'fit.compareParams': '参数数',
      'fit.compareWarnings': '提示',
      'fit.compareError': '错误',
      'fit.exportComparison': '导出比较结果 CSV',

      // Statistics page (stats.html)
      'stats.eyebrow': '统计平均 / 误差权重',
      'stats.title': '对单列数据（可带 σ）计算均值、标准误差，并生成 LaTeX 摘要表。',
      'stats.subtitle': '支持加权/非加权、样本/总体，并生成可直接引用的 LaTeX 摘要表，适用于误差评估与平均值汇总。',
      'stats.chip1': 'σ 加权',
      'stats.chip2': 'mpmath 精度',
      'stats.chip3': 'LaTeX 表格',
      'stats.workflowLabel': '统计工作流',
      'stats.valueColumnsLabel': '数值列',
      'stats.valueColumnsHint': '用逗号选择一个或多个数值列。',
      'stats.groupColumnLabel': '分组列（可选）',
      'stats.sigmaColumnLabel': '不确定度列（可选）',
      'stats.bootstrapTargetLabel': 'Bootstrap 目标',
      'stats.bootstrapConfidenceLabel': 'Bootstrap 置信水平',
      'stats.bootstrapResamplesLabel': 'Bootstrap 重采样次数',
      'stats.bootstrapSeedLabel': 'Bootstrap 随机种子',
      'stats.hypothesisTestLabel': '假设检验类型',
      'stats.hypothesisBColumnLabel': '第二列',
      'stats.hypothesisNullLabel': '零假设参数',
      'stats.hypothesisAlternativeLabel': '备择假设',
      'stats.hypothesisAlphaLabel': '显著性水平 α',
      'stats.hypothesisExpectedSourceLabel': '期望来源',
      'stats.hypothesisFittedParametersLabel': '拟合参数数',
      'stats.timeSeriesMethodLabel': '时间序列方法',
      'stats.timeSeriesTimeColumnLabel': '时间/索引列',
      'stats.timeSeriesWindowLabel': '窗口大小',
      'stats.timeSeriesMinPeriodsLabel': '最少点数',
      'stats.timeSeriesAlignmentLabel': '窗口对齐',
      'stats.timeSeriesDenominatorLabel': '标准差分母',
      'stats.timeSeriesEwmaParameterLabel': 'EWMA 参数',
      'stats.timeSeriesEwmaValueLabel': 'EWMA 数值',
      'stats.timeSeriesAdjustLabel': 'EWMA adjust',
      'stats.matrixMissingPolicyLabel': '矩阵缺失值策略',
      'stats.dataLabel': '数据',
      'stats.dataHint': '首行表头，第一列为数值，第二列（可选）为 σ。',
      'stats.dataExample': '支持格式：单列括号不确定度 <code>1.23(4)</code> 或 两列 <code>value sigma</code>。',
      'stats.modeLabel': '统计模式',
      'stats.modeHint': '选择统计方法与修正方式。',
      'stats.modeMean': '算术均值',
      'stats.modeDescriptive': '描述统计',
      'stats.modeWeighted': 'σ 加权均值',
      'stats.metricVariance': '方差',
      'stats.metricMedian': '中位数',
      'stats.metricQ1': '第一四分位数 Q1',
      'stats.metricQ3': '第三四分位数 Q3',
      'stats.metricIqr': '四分位距 IQR',
      'stats.metricMad': '中位数绝对偏差 MAD',
      'stats.metricSkewness': '偏度',
      'stats.metricExcessKurtosis': '超额峰度',
      'stats.useSample': '使用样本统计 (n-1 校正)',
      'stats.sampleHint': '不勾选则使用总体统计 (n 除数)。样本统计用于估计总体参数，总体统计用于描述已知数据集。',
      'stats.trimFractionLabel': '修剪比例（可选）',
      'stats.trimFractionPlaceholder': '留空或 0 表示关闭',
      'stats.trimFractionHint': '用于描述统计或 Bootstrap 修剪均值；每端按 floor(n × 修剪比例) 删除数据后计算均值。',
      'stats.useWeightedVariance': '使用加权方差计算',
      'stats.weightedVarianceHint': '勾选时使用加权平方和计算方差；不勾选时仅用有效点数计算非加权方差。',
      'stats.btnSubmit': '计算统计量并生成 LaTeX',
      'stats.submitHint': '如果提供 σ，将按所选模式进行权重/样本修正。',
      'stats.resultsTitle': '统计结果 · 模式：{mode}',
      'stats.resultsMeta': 'mp.dps: {precision} · 行数: {rows}',
      'stats.resultsTitlePrefix': '统计结果 · 模式：',
      'stats.coreMetrics': '核心统计量',
      'stats.metricName': '指标',
      'stats.metricValue': '值',
      'stats.metricUncertainty': '不确定度/备注',
      'stats.metricMode': '模式',
      'stats.metricCount': '数据点数',
      'stats.metricMean': '均值',
      'stats.metricTrimmedMean': '修剪均值',
      'stats.metricMeanCiLower': '均值 95% CI 下限',
      'stats.metricMeanCiUpper': '均值 95% CI 上限',
      'stats.metricMeanCiMargin': '均值 95% CI 半宽',
      'stats.metricMeanSampleSeForCi': 'CI 样本标准误差',
      'stats.metricWeightedSeKnownSigma': '已知 σ 加权 CI 标准误差',
      'stats.metricMeanCiDof': 'CI 自由度',
      'stats.metricMeanCiCritical': 'CI 临界值',
      'stats.metricMeanCiMethod': 'CI 方法',
      'stats.metricStd': '标准差',
      'stats.metricMin': '最小值',
      'stats.metricMax': '最大值',
      'stats.metricEffectiveN': '有效点数 n_eff',
      'stats.metricWeightedChiSquare': '加权均值 χ²',
      'stats.metricWeightedConsistencyDof': '加权一致性自由度',
      'stats.metricWeightedReducedChiSquare': '加权约化 χ²',
      'stats.metricBirgeRatio': 'Birge 比率',
      'stats.metricZeroSigmaAnchor': '零 σ 锚定',
      'stats.metricDropped': '忽略的数据点',
      'stats.exportResult': '导出统计结果 CSV',
      'stats.exportRaw': '导出原始数据 CSV',
      'stats.plotLabel': '统计图表',
      'stats.plotAlt': '统计图表',
      'stats.diagnosticsLabel': '诊断信息',

      // Root solving page
      'roots.eyebrow': '求根 / 方程组',
      'roots.title': '高精度求解单个方程或方程组的根。',
      'roots.subtitle': '支持单方程（标量）与方程组（联立）求解，可选不确定度传播，基于 mpmath 高精度。',
      'roots.chip1': '标量 / 联立',
      'roots.chip2': 'mpmath 精度',
      'roots.chip3': '不确定度传播',
      'roots.equationsLabel': '方程',
      'roots.equationsHint': '每行一个方程，写成 <code>= 0</code> 的左端表达式（如 <code>x**2 - 2</code>）。',
      'roots.equationsExample': '方程组示例：<code>x + y - 3</code> 与 <code>x - y - 1</code>（每行一个）。',
      'roots.equationsPlaceholder': 'x**2 - 2',
      'roots.unknownsLabel': '未知量',
      'roots.unknownsHint': '每行一个未知量与初值，格式 <code>名称 = 初值</code>。',
      'roots.unknownsExample': '示例：<code>x = 1</code>；方程组则每个未知量一行，如 <code>x = 0</code> 与 <code>y = 0</code>。',
      'roots.unknownsPlaceholder': 'x = 1',
      'roots.modeLabel': '求解模式',
      'roots.modeHint': '选择单方程或方程组求解。',
      'roots.modeScalar': '单方程（标量）',
      'roots.modeSystem': '方程组（联立）',
      'roots.uncertaintyLabel': '不确定度方法',
      'roots.uncertaintyOff': '关闭',
      'roots.uncertaintyTaylor': '泰勒展开',
      'roots.uncertaintyMonteCarlo': '蒙特卡洛',
      'roots.uncertaintyHint': '仅当方程含带不确定度的常量时生效。',
      'roots.constantsLabel': '常数（可选）',
      'roots.constantsHint': '每行一个常数 <code>名称 数值</code>，数值可用 <code>1.23(4)</code> 记号带不确定度；方程中直接使用常数名。',
      'roots.constantsPlaceholder': 'A 2.0000(4)',
      'roots.constantsExample': '示例：<code>A 2.0000(4)</code>，方程 <code>x**2 - A</code>；留空表示不使用常数。',
      'roots.mcSamplesLabel': '蒙特卡洛样本数',
      'roots.mcSamplesHint': '留空使用默认值 2000；样本越多越稳定，但耗时更长。',
      'roots.mcSeedLabel': '随机种子（可选）',
      'roots.mcSeedHint': '留空表示随机；填写相同的种子可复现结果。',
      'roots.displayDigitsLabel': '结果显示位数',
      'roots.btnSubmit': '求解方程',
      'roots.submitHint': '从给定初值出发数值求根。',
      'roots.resultsTitlePrefix': '求根结果 · 模式：',
      'roots.backend': '后端',
      'roots.rootsLabel': '根',
      'roots.colName': '未知量',
      'roots.colValue': '值',
      'roots.colUncertainty': '不确定度',
      'roots.latexLabel': 'LaTeX',

      // Help system
      'help.formulaTitle': '可用函数',
      'help.methodTitle': '外推方法说明',
      'help.close': '关闭',

      // Errors
      'errors.invalid_input': '输入无效。',
      'errors.missing_data': '请粘贴数据或上传文本文件。',
      'errors.missing_uncertainty_data': '请粘贴不确定度数据或上传文本文件。',
      'errors.missing_fit_data': '请粘贴拟合数据或上传文本文件。',
      'errors.missing_formula': '请输入公式。',
      'errors.missing_equations': '请至少输入一个方程。',
      'errors.missing_unknowns': '请至少输入一个未知量。',
      'errors.file_parse_failed': '文件解析失败。',
      'errors.compute_failed': '计算失败。',
      'errors.network_error': '网络错误，请稍后重试。',
      'errors.formula_parse_failed': '公式解析失败。',
      'errors.non_positive_log_axis': '对数坐标要求数据为正。',
      'errors.units_unsupported_on_web': '当前模式下不支持启用单位运算（Web 端为只读单位标注）。',
      'errors.help_load_failed': '加载帮助信息失败。',
      'errors.help_not_found': '未找到帮助信息。',
      'errors.ui_specs_load_failed': '界面参数加载失败：方法参数与帮助可能不可用，请刷新页面重试。',
      'errors.unknown': '发生未知错误。',

      // Spreadsheet editor
      'spreadsheet.addCol': '+ 列',
      'spreadsheet.addRow': '+ 行',
      'spreadsheet.clear': '清除',
      'spreadsheet.textView': '文本视图',
      'spreadsheet.tableView': '表格视图',
      'spreadsheet.editData': '编辑数据',
      'spreadsheet.done': '完成',
      'spreadsheet.clickToEdit': '✎ 编辑',
      'spreadsheet.closeEditor': '关闭表格编辑器',
      'spreadsheet.textViewLabel': '表格文本视图',
      'spreadsheet.clearConfirm': '确定清空表格数据吗？',
      'spreadsheet.pasteTooLarge': '粘贴内容超过大小上限。',
      'spreadsheet.pasteTooManyRows': '粘贴内容超过行数上限。',
      'spreadsheet.pasteTooManyColumns': '粘贴内容超过列数上限。',
      'spreadsheet.pasteTooManyCells': '粘贴内容超过单元格总数上限。',
      'btn.copyCode': '复制',
      'btn.copied': '已复制',
    },

    en: {
      // Streaming computation
      'stream.stage.queued': 'Queued for computation',
      'stream.stage.computing': 'Computing',
      'stream.stage.latex': 'Generating LaTeX',
      'stream.stage.plots': 'Generating plots',
      'stream.stage.pdf': 'Generating PDF',
      'stream.stage.rendering': 'Rendering page',
      'stream.elapsed': 'Elapsed',
      'stream.cancel': 'Cancel',
      'stream.cancelled': 'Cancelled',
      'stream.connectionLost': 'Progress connection lost; computation status is unknown.',
      'stream.resubmit': 'Resubmit',

      // Workbench empty state
      'workbench.emptyAria': 'Results preview',
      'workbench.emptyTitle': 'Ready for results',
      'workbench.emptyHint': 'Configure data and method on the left and submit to view tables, diagnostics, plots, and LaTeX exports here.',
      'workbench.emptyStep1': 'Paste or upload data',
      'workbench.emptyStep2': 'Select method & precision',
      'workbench.emptyStep3': 'Run & export LaTeX',

      // Collaboration
      'collab.open': 'Collaborate',
      'collab.close': 'Close',
      'collab.name': 'Display name',
      'collab.create': 'Create session',
      'collab.join': 'Join session',
      'collab.leave': 'Leave',
      'collab.link': 'Share link (holders can read and edit)',
      'collab.copy': 'Copy link',
      'collab.participants': 'Participants',
      'collab.connected': 'Connected',
      'collab.disconnected': 'Disconnected',
      'collab.joined': 'Participant joined:',
      'collab.left': 'Participant left:',
      'collab.error': 'Collaboration request failed. Please retry.',
      'collab.copied': 'Link copied.',
      'collab.copyFailed': 'Copy failed. Please copy the link manually.',
      'collab.nameRequired': 'Enter a display name first.',
      'collab.invited': 'Invitation received. Enter a display name to join.',
      'collab.invalidLink': 'Invalid collaboration link.',
      'collab.tooLarge': 'Data too large (64 KiB patch, 512 KiB shared state limit).',
      'collab.stateError': 'Collaboration operation failed (authorization expired or data too large).',

      // Navigation
      'nav.extrapolation': 'Extrapolation',
      'nav.uncertainty': 'Error Propagation',
      'nav.fitting': 'Fitting',
      'nav.statistics': 'Statistics',
      'nav.rootSolving': 'Root Solving',
      'nav.docs': 'Docs',
      'nav.docsTitle': 'View documentation',

      // Brand
      'brand.subtitle': 'High-Precision Extrapolation & Error Analysis Tool',

      // Aria labels
      'aria.langToggle': 'Language toggle',
      'aria.themeToggle': 'Toggle theme',

      // Footer
      'footer.version': 'DataLab Web - Version',
      'footer.deployHint': 'For production deployment, refer to',
      'footer.docsLink': 'Documentation',
      'footer.deployHintSuffix': '.',

      // Documentation page
      'docs.title': 'Documentation',
      'docs.subtitle': 'User Guide & Technical Documentation',
      'docs.backToHome': 'Back to Home',
      'docs.fullDocSite': 'Full Documentation Site (MkDocs)',
      'docs.tableOfContents': 'Table of Contents',
      'docs.previous': 'Previous',
      'docs.next': 'Next',

      // Common buttons
      'btn.submit': 'Submit',
      'btn.run': 'Run',
      'btn.download': 'Download',
      'btn.downloadCSV': 'Download CSV',
      'btn.downloadCSVDisplayed': 'Export as displayed',
      'btn.downloadPDF': 'Download PDF',
      'btn.generate': 'Generate',
      'btn.calculate': 'Calculate',
      'btn.reset': 'Reset',
      'btn.export': 'Export',

      // Common labels
      'label.dataInput': 'Data Input',
      'label.parameters': 'Parameters',
      'label.results': 'Results',
      'label.value': 'Value',
      'label.latex': 'LaTeX',
      'label.plot': 'Plot',
      'label.uncertainty': 'Uncertainty',
      'label.optional': 'Optional',
      'label.required': 'Required',
      'label.method': 'Method',
      'label.rows': 'Rows',
      'label.points': 'Points',
      'label.default': 'Default',
      'label.latexTable': 'LaTeX Table',
      'label.pdfFallback': 'If preview is unavailable, please download the PDF.',
      'label.tableCaption': 'Table caption',
      'label.pdfPreviewTitle': 'PDF preview',
      'feedback.copyFailed': 'Copy failed: the browser blocked clipboard access. The code is now selected; press Ctrl+C (⌘C on Mac) to copy it.',
      'feedback.pdfPreviewFailed': 'The PDF preview could not be loaded. Use “Download PDF” above to open it in your viewer.',

      // Common checkboxes
      'checkbox.useFile': 'Use file input',
      'checkbox.useDcolumn': 'Use dcolumn alignment',
      'checkbox.useCaption': 'Use caption',
      'checkbox.compilePDF': 'Compile PDF',
      'checkbox.generatePlots': 'Generate plots',
      'checkbox.useScientific': 'Use scientific notation',

      // Common placeholders
      'placeholder.pasteData': 'Paste data text',
      'placeholder.uploadFile': 'Upload UTF-8 text file',
      'placeholder.optionalCaption': 'Optional caption',
      'placeholder.latexEngine': 'pdflatex or xelatex path',

      // Common hints
      'hint.mpPrecision': 'Affects calculation precision; leave blank for default',
      'hint.uploadUTF8': 'UTF-8 encoded text files only',
      'hint.dataFormat': 'First row: headers, following rows: data, columns separated by space or tab',

      // Extrapolation page
      'extrap.eyebrow': 'Sequence Extrapolation · High-Precision',
      'extrap.title': 'Complete extrapolation, error propagation, fitting & LaTeX generation in your browser.',
      'extrap.subtitle': 'Paste multi-column data, select algorithms, instantly obtain extrapolation results and copyable LaTeX tables/formulas. Ideal for high-precision numerical extrapolation, error analysis, and theoretical computation post-processing.',
      'extrap.chip1': 'Power-law / Sequence Acceleration / Custom Formulas',
      'extrap.chip2': 'Error Propagation & Statistics',
      'extrap.chip3': 'One-Click LaTeX Export',
      'extrap.sectionData': 'Data Input',
      'extrap.dataLabel': 'Multi-column extrapolation data',
      'extrap.dataHint': 'First row as header, following rows as data sets.',
      'extrap.pasteLabel': 'Paste data text',
      'extrap.dataExample': 'Example format: <code>A B C</code> as header; values separated by space or tab.',
      'extrap.uploadLabel': 'Upload UTF-8 text file',
      'extrap.sectionMethod': 'Extrapolation Method & Parameters',
      'extrap.methodLabel': 'Extrapolation method',
      'extrap.methodHint': 'Choose extrapolation algorithm and its specific parameters.',
      'extrap.methodPowerLaw': 'Power-law Extrapolation (3-point)',
      'extrap.methodRichardson': 'Richardson Sequence Acceleration',
      'extrap.methodShanks': 'Shanks Transform / Wynn ε',
      'extrap.methodLevinU': 'Levin u-transform',
      'extrap.methodCustom': 'Custom Formula (A,B,C)',
      'extrap.methodQuadratic': 'Default 3-point Formula',
      'extrap.refColumnLabel': 'Reference Column (for σ)',
      'extrap.refColumnModeAria': 'Reference column mode',
      'extrap.refColumnModeManual': 'Manual input',
      'extrap.refColumnAutoMaxDiff': 'Max-diff column',
      'extrap.refColumnPlaceholder': 'Default: 3rd column',
      'extrap.refColumnHint': 'Header name or column number (1-indexed), used to calculate |E∞-reference|; or choose “Max-diff column” to auto-select the largest-deviation reference.',
      'extrap.formulaLabel': 'Custom extrapolation formula',
      'extrap.formulaPlaceholder': 'e.g., (C - B)^2/(B - A) + C',
      'extrap.formulaHint': 'Use A/B/C or x1/x2/x3 for columns; supports Sin[x]/Cos[x]/Log[x]/Exp[x]/Sqrt[x]/Abs[x]',
      'extrap.sectionPrecision': 'Numerical Precision & LaTeX Output',
      'extrap.precisionHint': 'Precision control and formatting',
      'extrap.mpPrecisionLabel': 'Multi-precision mp.dps (optional)',
      'extrap.latexPrecisionLabel': 'LaTeX precision (significant digits)',
      'extrap.groupSizeLabel': 'Group size',
      'extrap.resultDigitsLabel': 'Result uncertainty significant digits',
      'extrap.captionLabel': 'Table caption',
      'extrap.latexEngineLabel': 'LaTeX engine (optional)',
      'extrap.customFormulaLabel': 'Custom formula',
      'extrap.customFormulaPlaceholder': 'e.g., (C - B)^2/(B - A) + C or Exp[-x1]*Sin[x2]',
      'extrap.customFormulaHint': 'Same parser as error propagation: supports Sin[x], Cos[x], Log[x], Exp[x], Sqrt[x]; use A/B/C, headers, or x1/x2 aliases.',
      'extrap.functionHelpBtn': 'Function help',
      'extrap.levinVariantLabel': 'Levin variant',
      'extrap.levinVariantPlaceholder': 'u',
      'extrap.powerLawParamsLabel': 'Power-law parameters',
      'extrap.powerExponentLabel': 'Fixed power exponent p (optional)',
      'extrap.powerExponentPlaceholder': 'Solve p automatically',
      'extrap.powerSeedLabel': 'p initial guess',
      'extrap.powerSeedPlaceholder': '1.0',
      'extrap.powerSeedGuessesLabel': 'p seed list (optional)',
      'extrap.powerSeedGuessesPlaceholder': 'e.g., 0.5, 1, 2, -1',
      'extrap.powerSeedGuessesHint': 'Comma or whitespace separated; leave blank to use defaults.',
      'extrap.mpPrecisionHint': 'Power-law/sequence acceleration benefits from high precision; leave blank for default.',
      'extrap.warningCount': 'Warnings',
      'extrap.plotsTitle': 'Extrapolation plot - Row {index}',
      'extrap.plotsAlt': 'Extrapolation trend plot - Row {index}',
      'extrap.latexCopyHint': 'Copy directly into a .tex file.',
      'extrap.btnSubmit': 'Run Extrapolation & Generate LaTeX',
      'extrap.submitHint': 'All methods share the same high-precision core.',
      'extrap.resultsTitle': 'Extrapolation Results',
      'extrap.resultsMeta': 'mp.dps: {precision} · Method: {method} · Rows: {rows}',
      'extrap.formatDecimalPlacesLabel': 'Decimal places',
      'extrap.formatSignificantDigitsLabel': 'Significant digits',
      'extrap.formatDigitsLabel': 'Display digits',
      'extrap.formatControlLabel': 'Use scientific notation for results',
      'extrap.mpPrecisionPlaceholder': '16',
      'extrap.resultDigitsPlaceholder': '1',
      'extrap.latexPrecisionPlaceholder': '20',
      'extrap.latexEnginePlaceholder': 'pdflatex or xelatex path',
      'extrap.tableHeaderIndex': '#',
      'extrap.tableHeaderValue': 'Extrapolated Value',
      'extrap.tableHeaderUncertainty': 'Uncertainty',
      'extrap.tableHeaderLatex': 'LaTeX Format',

      // Error propagation page
      'error.eyebrow': 'Error Propagation',
      'error.title': 'Compute formula on data with uncertainties in browser, get σ propagation results and LaTeX tables.',
      'error.subtitle': 'Supports 1.23(4)[-2] notation, constants file & Mathematica-style formulas. Auto-computes partial derivatives and uncertainty synthesis.',
      'error.chip1': 'Numerical derivatives',
      'error.chip2': 'mpmath high-precision',
      'error.chip3': 'Constants + data propagation',
      'error.dataLabel': 'Data with uncertainties',
      'error.dataHint': 'First row: headers, following rows use 1.23(4)[-2] notation; parenthesis for last-digit uncertainty, brackets for 10\'s exponent.',
      'error.pasteLabel': 'Paste data text',
      'error.dataExample': 'Example: <code>E1 E2 E3</code> as headers; values separated by space or tab.',
      'error.uploadLabel': 'Upload UTF-8 text file',
      'error.formulaLabel': 'Error propagation formula',
      'error.formulaHint': 'Functions use Mathematica-style capitalized names with square brackets: e.g., <code>Sin[x1]</code>, <code>Log[ALPHA]</code>.',
      'error.formulaPlaceholder': 'e.g., x1*ALPHA + x2/x3 + Sin[x3]',
      'error.formulaHelpBtn': 'View available functions',
      'error.formulaExample': 'Use header names or x1/x2/x3 aliases; constant names must match constants list.',
      'error.methodLabel': 'Propagation Method',
      'error.methodHint': 'Choose Taylor expansion or Monte Carlo sampling; Taylor currently supports up to order 2.',
      'error.methodSelectLabel': 'Method',
      'error.methodTaylor': 'Taylor (derivative)',
      'error.methodMonteCarlo': 'Monte Carlo',
      'error.orderLabel': 'Order',
      'error.orderHint': 'Order 1: linear; order 2: includes Hessian contributions.',
      'error.mcSamplesLabel': 'MC samples',
      'error.mcSamplesHint': 'More samples are more stable but slower.',
      'error.mcSeedLabel': 'Seed (optional)',
      'error.mcSeedHint': 'Leave blank for random; set an integer for reproducibility.',
      'error.constantsLabel': 'Constants (optional)',
      'error.constantsHint': 'Same 1.23(4)[-2] notation as data, can use text or file input.',
      'error.enableConstants': 'Enable constants',
      'error.pasteConstants': 'Paste constants list',
      'error.constantsExample': 'Example: <code>ALPHA 7.2973525693(11)[-3]</code>',
      'error.uploadConstants': 'Upload constants file',
      'error.precisionLabel': 'Numerical Precision & LaTeX Output',
      'error.precisionHint': 'Precision control and formatting.',
      'error.mpPrecisionLabel': 'Multi-precision mp.dps (optional)',
      'error.mpPrecisionHint': 'Affects derivative and synthesis precision; leave blank for default.',
      'error.latexPrecisionLabel': 'LaTeX precision (significant digits)',
      'error.resultDigitsLabel': 'Result uncertainty significant digits',
      'error.latexEngineLabel': 'LaTeX engine (optional)',
      'error.btnSubmit': 'Run Error Propagation & Generate LaTeX',
      'error.submitHint': 'Uncertainties from both constants and data participate in derivative synthesis.',
      'error.resultsTitle': 'Error Propagation Results',
      'error.resultsMeta': 'mp.dps: {precision} · Rows: {rows}',
      'error.tableResult': 'Result Value',
      'error.tableUncertainty': 'Uncertainty',
      'error.tableLatex': 'LaTeX Format',
      'error.plotLabel': 'Uncertainty Contribution Breakdown',
      'error.plotAlt': 'Uncertainty contribution plot',

      // Fitting page
      'fit.eyebrow': 'Explicit Model Fitting',
      'fit.title': 'Use the high-precision fitting core in browser to run explicit models and output parameters and residual plots.',
      'fit.subtitle': 'Paste x,y,(σ) data to run polynomial, inverse-power, Padé, power-limit, or custom models, then inspect parameters, AIC/BIC/R², residuals, and fitted curves.',
      'fit.chip1': 'Explicit models',
      'fit.chip2': 'mpmath precision control',
      'fit.chip3': 'Residual/histogram visualization',
      'fit.dataLabel': 'Fitting data',
      'fit.dataHint': 'First row: headers, must include at least x and y, third column (optional) is σ.',
      'fit.dataExample': 'Supports parenthesis uncertainty: <code>2.1(5)</code> or separate sigma column: <code>x y sigma</code>',
      'fit.xColumnLabel': 'x column name',
      'fit.xColumnPlaceholder': 'Default: first column',
      'fit.targetColumnLabel': 'Target column (y)',
      'fit.targetColumnPlaceholder': 'Default: second column',
      'fit.sigmaColumnLabel': 'σ column name (optional, leave blank to use y parenthesis uncertainty)',
      'fit.weightLabel': 'Statistical/Systematic:',
      'fit.weightCheckbox': 'Statistical error weighting (sigma)',
      'fit.mcmcRefineCheckbox': 'MCMC refinement (polynomial / inverse-power)',
      'fit.scaleErrorsCheckbox': 'Scale parameter errors by √χ²_red',
      'fit.scaleErrorsTooltip': 'Weighted fits only. By default σ is treated as the known absolute error (covariance (JᵀWJ)⁻¹); when checked it is also multiplied by χ²/dof.',
      'fit.scaleErrorsHelpBtn': 'Error convention help',
      'fit.modeLabel': 'Fitting mode',
      'fit.modeCustom': 'Custom model expression',
      'fit.modePoly': 'Polynomial fit',
      'fit.modeInverse': '1/x^p expansion',
      'fit.modePade': 'Padé fit',
      'fit.modePowerLimit': 'Power-law limit fit',
      'fit.modeComparison': 'Selected-fit comparison',
      'fit.modeSelfConsistent': 'Self-consistent / implicit model',
      'fit.customExprLabel': 'Custom model expression',
      'fit.customExprPlaceholder': 'e.g., A*x**(-p) + C',
      'fit.customParamsLabel': 'Parameter config (JSON)',
      'fit.varMappingLabel': 'Variable mapping (var: column name, one pair per line, default x if blank)',
      'fit.implicitEquationLabel': 'Implicit equation',
      'fit.implicitEquationPlaceholder': 'e.g., A*Exp(-B/x*y)',
      'fit.implicitVariableLabel': 'Implicit variable',
      'fit.implicitVariablePlaceholder': 'e.g., y',
      'fit.implicitOutputLabel': 'Output expression',
      'fit.implicitOutputPlaceholder': 'e.g., y',
      'fit.implicitParamsLabel': 'Parameter config (JSON, optional)',
      'fit.implicitInitialLabel': 'Initial value',
      'fit.implicitToleranceLabel': 'Convergence tolerance',
      'fit.implicitMaxIterLabel': 'Max iterations',
      'fit.polyDegreeLabel': 'Polynomial max degree',
      'fit.logScaleLabel': 'Axis log scale',
      'fit.logScalePlaceholder': 'x / y / xy, leave blank for linear',
      'fit.btnSubmit': 'Run Fitting & Generate LaTeX',
      'fit.submitHint': 'Supports polynomial, inverse-power, Padé, power-limit, and custom expressions.',
      'fit.resultsTitle': 'Fitting Results · Model: {model}',
      'fit.resultsMeta': 'mp.dps: {precision} · Points: {points}',
      'fit.paramsLabel': 'Parameters',
      'fit.paramsHint': 'Including ± total uncertainty.',
      'fit.paramTable': 'Parameter',
      'fit.valueTable': 'Value ± σ',
      'fit.exportParams': 'Export fitting results CSV',
      'fit.metricsLabel': 'Metrics',
      'fit.metricsHint': 'Includes AIC/BIC for manual model comparison.',
      'fit.plotLabel': 'Fitting & Residual Plots',
      'fit.plotHint': 'Rendered with Matplotlib showing fitted and residual curves.',
      'fit.summaryLabel': 'Fit Summary',
      'fit.summaryHint': 'Includes model metrics with AIC/χ².',
      'fit.latexCopyHint': 'Can be directly copied to .tex file.',
      'fit.sectionMethod': 'Fitting Mode & Parameters',
      'fit.sectionMethodHint': 'Choose fitting mode and its specific parameters.',
      'fit.powerLimitHint': 'Uses template A*x**(-p)+C, p≥0.1; parameter seeds follow built-in defaults.',
      'fit.resultsTitlePrefix': 'Fitting Results · Model:',
      'fit.comparisonCandidatesLabel': 'Selected fits (JSON)',
      'fit.comparisonCandidatesHint': 'Only the fits explicitly listed here are compared; JSON list order is preserved.',
      'fit.comparisonResultsLabel': 'Selected-fit comparison',
      'fit.comparisonResultsHint': 'Shows status and metrics for each fit in input order.',
      'fit.metricChiSquarePValue': 'χ² p-value',
      'fit.metricMaxStandardizedResidual': 'Max standardized residual',
      'fit.correlationsLabel': 'Parameter Correlations',
      'fit.correlationsHint': 'Covariance-derived correlation coefficients.',
      'fit.correlationsParamI': 'Parameter i',
      'fit.correlationsParamJ': 'Parameter j',
      'fit.correlationsValue': 'Correlation',
      'fit.residualsLabel': 'Standardized Residuals',
      'fit.residualsHint': 'Sigma, weight, or RMSE-normalized residual diagnostics.',
      'fit.residualsRow': 'Row',
      'fit.residualsValue': 'Value',
      'fit.residualsType': 'Type',
      'fit.compareOrder': 'Order',
      'fit.compareId': 'ID',
      'fit.compareModel': 'Model',
      'fit.compareStatus': 'Status',
      'fit.compareParams': 'Parameters',
      'fit.compareWarnings': 'Warnings',
      'fit.compareError': 'Error',
      'fit.exportComparison': 'Export comparison CSV',

      // Statistics page
      'stats.eyebrow': 'Statistical Average / Error Weighting',
      'stats.title': 'Calculate mean, standard error for single-column data (with optional σ), generate LaTeX summary table.',
      'stats.subtitle': 'Supports weighted/unweighted, sample/population, generates citation-ready LaTeX summary table for error assessment and average summary.',
      'stats.chip1': 'σ weighting',
      'stats.chip2': 'mpmath precision',
      'stats.chip3': 'LaTeX table',
      'stats.workflowLabel': 'Statistics workflow',
      'stats.valueColumnsLabel': 'Value columns',
      'stats.valueColumnsHint': 'Select one or more value columns separated by commas.',
      'stats.groupColumnLabel': 'Group column (optional)',
      'stats.sigmaColumnLabel': 'Uncertainty column (optional)',
      'stats.bootstrapTargetLabel': 'Bootstrap target',
      'stats.bootstrapConfidenceLabel': 'Bootstrap confidence level',
      'stats.bootstrapResamplesLabel': 'Bootstrap resamples',
      'stats.bootstrapSeedLabel': 'Bootstrap random seed',
      'stats.hypothesisTestLabel': 'Hypothesis test kind',
      'stats.hypothesisBColumnLabel': 'Second column',
      'stats.hypothesisNullLabel': 'Null parameter',
      'stats.hypothesisAlternativeLabel': 'Alternative',
      'stats.hypothesisAlphaLabel': 'Significance α',
      'stats.hypothesisExpectedSourceLabel': 'Expected source',
      'stats.hypothesisFittedParametersLabel': 'Fitted parameter count',
      'stats.timeSeriesMethodLabel': 'Time-series method',
      'stats.timeSeriesTimeColumnLabel': 'Time/index column',
      'stats.timeSeriesWindowLabel': 'Window size',
      'stats.timeSeriesMinPeriodsLabel': 'Minimum periods',
      'stats.timeSeriesAlignmentLabel': 'Window alignment',
      'stats.timeSeriesDenominatorLabel': 'Standard-deviation denominator',
      'stats.timeSeriesEwmaParameterLabel': 'EWMA parameter',
      'stats.timeSeriesEwmaValueLabel': 'EWMA value',
      'stats.timeSeriesAdjustLabel': 'EWMA adjust',
      'stats.matrixMissingPolicyLabel': 'Matrix missing-data policy',
      'stats.dataLabel': 'Data',
      'stats.dataHint': 'First row: header, first column: values, second column (optional): σ.',
      'stats.dataExample': 'Supported formats: single column parenthesis <code>1.23(4)</code> or two columns <code>value sigma</code>.',
      'stats.modeLabel': 'Statistical mode',
      'stats.modeHint': 'Choose statistical method and correction.',
      'stats.modeMean': 'Arithmetic mean',
      'stats.modeDescriptive': 'Descriptive statistics',
      'stats.modeWeighted': 'σ weighted mean',
      'stats.metricVariance': 'Variance',
      'stats.metricMedian': 'Median',
      'stats.metricQ1': 'Q1',
      'stats.metricQ3': 'Q3',
      'stats.metricIqr': 'IQR',
      'stats.metricMad': 'MAD',
      'stats.metricSkewness': 'Skewness',
      'stats.metricExcessKurtosis': 'Excess kurtosis',
      'stats.useSample': 'Use sample statistics (n-1 correction)',
      'stats.sampleHint': 'Unchecked uses population statistics (n divisor). Sample statistics for population parameter estimation, population statistics for known dataset description.',
      'stats.trimFractionLabel': 'Trim fraction (optional)',
      'stats.trimFractionPlaceholder': 'Blank or 0 disables trimming',
      'stats.trimFractionHint': 'For descriptive statistics or bootstrap trimmed mean. Each tail removes floor(n × trim fraction) values before averaging.',
      'stats.useWeightedVariance': 'Use weighted variance calculation',
      'stats.weightedVarianceHint': 'Checked uses weighted sum of squares for variance; unchecked uses effective count for unweighted variance.',
      'stats.btnSubmit': 'Calculate Statistics & Generate LaTeX',
      'stats.submitHint': 'If σ provided, will apply weighting/sample correction as selected.',
      'stats.resultsTitle': 'Statistics Results · Mode: {mode}',
      'stats.resultsMeta': 'mp.dps: {precision} · Rows: {rows}',
      'stats.resultsTitlePrefix': 'Statistics Results · Mode:',
      'stats.coreMetrics': 'Core Statistics',
      'stats.metricName': 'Metric',
      'stats.metricValue': 'Value',
      'stats.metricUncertainty': 'Uncertainty/Notes',
      'stats.metricMode': 'Mode',
      'stats.metricCount': 'Data points',
      'stats.metricMean': 'Mean',
      'stats.metricTrimmedMean': 'Trimmed mean',
      'stats.metricMeanCiLower': 'Mean 95% CI lower',
      'stats.metricMeanCiUpper': 'Mean 95% CI upper',
      'stats.metricMeanCiMargin': 'Mean 95% CI margin',
      'stats.metricMeanSampleSeForCi': 'CI sample SE',
      'stats.metricWeightedSeKnownSigma': 'Known-sigma weighted CI SE',
      'stats.metricMeanCiDof': 'CI dof',
      'stats.metricMeanCiCritical': 'CI critical value',
      'stats.metricMeanCiMethod': 'CI method',
      'stats.metricStd': 'Standard deviation',
      'stats.metricMin': 'Minimum',
      'stats.metricMax': 'Maximum',
      'stats.metricEffectiveN': 'Effective count n_eff',
      'stats.metricWeightedChiSquare': 'Weighted mean chi-square',
      'stats.metricWeightedConsistencyDof': 'Weighted consistency dof',
      'stats.metricWeightedReducedChiSquare': 'Weighted reduced chi-square',
      'stats.metricBirgeRatio': 'Birge ratio',
      'stats.metricZeroSigmaAnchor': 'Zero-sigma anchor',
      'stats.metricDropped': 'Dropped data points',
      'stats.exportResult': 'Export statistics CSV',
      'stats.exportRaw': 'Export raw data CSV',
      'stats.plotLabel': 'Statistical Charts',
      'stats.plotAlt': 'Statistical chart',
      'stats.diagnosticsLabel': 'Diagnostics',

      // Root solving page
      'roots.eyebrow': 'Root Solving / Systems',
      'roots.title': 'Solve the roots of a single equation or a system of equations at high precision.',
      'roots.subtitle': 'Supports single-equation (scalar) and system solves with optional uncertainty propagation, backed by mpmath precision.',
      'roots.chip1': 'Scalar / System',
      'roots.chip2': 'mpmath precision',
      'roots.chip3': 'Uncertainty propagation',
      'roots.equationsLabel': 'Equations',
      'roots.equationsHint': 'One equation per line, as the left-hand side of <code>= 0</code> (e.g. <code>x**2 - 2</code>).',
      'roots.equationsExample': 'System example: <code>x + y - 3</code> and <code>x - y - 1</code> (one per line).',
      'roots.equationsPlaceholder': 'x**2 - 2',
      'roots.unknownsLabel': 'Unknowns',
      'roots.unknownsHint': 'One unknown and initial guess per line, as <code>name = guess</code>.',
      'roots.unknownsExample': 'Example: <code>x = 1</code>; for a system, one unknown per line, e.g. <code>x = 0</code> and <code>y = 0</code>.',
      'roots.unknownsPlaceholder': 'x = 1',
      'roots.modeLabel': 'Solve mode',
      'roots.modeHint': 'Choose single-equation or system solving.',
      'roots.modeScalar': 'Single equation (scalar)',
      'roots.modeSystem': 'System (simultaneous)',
      'roots.uncertaintyLabel': 'Uncertainty method',
      'roots.uncertaintyOff': 'Off',
      'roots.uncertaintyTaylor': 'Taylor expansion',
      'roots.uncertaintyMonteCarlo': 'Monte Carlo',
      'roots.uncertaintyHint': 'Only applies when equations contain constants with uncertainty.',
      'roots.constantsLabel': 'Constants (optional)',
      'roots.constantsHint': 'One constant per line as <code>name value</code>; values may carry an uncertainty in <code>1.23(4)</code> notation. Use the constant names directly in the equations.',
      'roots.constantsPlaceholder': 'A 2.0000(4)',
      'roots.constantsExample': 'Example: <code>A 2.0000(4)</code> with equation <code>x**2 - A</code>; leave blank to use no constants.',
      'roots.mcSamplesLabel': 'Monte Carlo samples',
      'roots.mcSamplesHint': 'Leave blank for the default of 2000; more samples are more stable but slower.',
      'roots.mcSeedLabel': 'Seed (optional)',
      'roots.mcSeedHint': 'Leave blank for random; the same seed reproduces the result.',
      'roots.displayDigitsLabel': 'Result display digits',
      'roots.btnSubmit': 'Solve equations',
      'roots.submitHint': 'Numerically find roots starting from the given initial guesses.',
      'roots.resultsTitlePrefix': 'Root Solving Results · Mode:',
      'roots.backend': 'Backend',
      'roots.rootsLabel': 'Roots',
      'roots.colName': 'Unknown',
      'roots.colValue': 'Value',
      'roots.colUncertainty': 'Uncertainty',
      'roots.latexLabel': 'LaTeX',

      // Help system
      'help.formulaTitle': 'Available Functions',
      'help.methodTitle': 'Extrapolation Method Description',
      'help.close': 'Close',

      // Errors
      'errors.invalid_input': 'Invalid input.',
      'errors.missing_data': 'Please paste data or upload a text file.',
      'errors.missing_uncertainty_data': 'Please paste uncertainty data or upload a text file.',
      'errors.missing_fit_data': 'Please paste fitting data or upload a text file.',
      'errors.missing_formula': 'Please enter a formula.',
      'errors.missing_equations': 'Please enter at least one equation.',
      'errors.missing_unknowns': 'Please enter at least one unknown.',
      'errors.file_parse_failed': 'Failed to parse file.',
      'errors.compute_failed': 'Computation failed.',
      'errors.network_error': 'Network error. Please try again.',
      'errors.formula_parse_failed': 'Failed to parse formula.',
      'errors.non_positive_log_axis': 'Log-scale axis requires positive values.',
      'errors.units_unsupported_on_web': 'Active unit evaluation is not supported in this mode (web units are display-only).',
      'errors.help_load_failed': 'Failed to load help information.',
      'errors.help_not_found': 'Help information not found.',
      'errors.ui_specs_load_failed': 'Failed to load UI parameters: method options and help may be unavailable. Please reload the page.',
      'errors.unknown': 'An unknown error occurred.',

      // Spreadsheet editor
      'spreadsheet.addCol': '+ Column',
      'spreadsheet.addRow': '+ Row',
      'spreadsheet.clear': 'Clear',
      'spreadsheet.textView': 'Text View',
      'spreadsheet.tableView': 'Table View',
      'spreadsheet.editData': 'Edit Data',
      'spreadsheet.done': 'Done',
      'spreadsheet.clickToEdit': '✎ Edit',
      'spreadsheet.closeEditor': 'Close spreadsheet editor',
      'spreadsheet.textViewLabel': 'Spreadsheet text view',
      'spreadsheet.clearConfirm': 'Clear all spreadsheet data?',
      'spreadsheet.pasteTooLarge': 'Pasted content exceeds the size limit.',
      'spreadsheet.pasteTooManyRows': 'Pasted content exceeds the row limit.',
      'spreadsheet.pasteTooManyColumns': 'Pasted content exceeds the column limit.',
      'spreadsheet.pasteTooManyCells': 'Pasted content exceeds the cell limit.',
      'btn.copyCode': 'Copy',
      'btn.copied': 'Copied',
    }
  };

  // Current language
  const serverLang = document.querySelector('meta[name="datalab-language"]')?.content;
  const initialLang = serverLang && /^(zh|zh-cn|zh_cn|cn|en|en-us|en_us)$/i.test(serverLang)
    ? serverLang.toLowerCase().startsWith('en') ? 'en' : 'zh'
    : localStorage.getItem('datalab_lang');
  let currentLang = initialLang || 'zh';

  // i18n module
  const i18nModule = {
    /**
     * Get translation for a key
     */
    t: function(key, params) {
      const dict = translations[currentLang] || translations.zh;
      let text = dict[key] || key;

      // Simple parameter interpolation: {param}
      if (params) {
        for (const [key, value] of Object.entries(params)) {
          text = text.replace(new RegExp(`\\{${key}\\}`, 'g'), value);
        }
      }

      return text;
    },

    /**
     * Set current language
     */
    setLang: function(lang) {
      if (translations[lang]) {
        currentLang = lang;
        localStorage.setItem('datalab_lang', lang);
        document.documentElement.lang = lang === 'zh' ? 'zh-CN' : 'en';
        try {
          const url = new URL(window.location.href);
          url.searchParams.set('lang', lang);
          window.history.replaceState(null, '', url.pathname + url.search + url.hash);
        } catch (e) {}
      }
    },

    /**
     * Get current language
     */
    getLang: function() {
      return currentLang;
    },

    /**
     * Apply i18n to all elements with data-i18n attribute
     */
    applyI18n: function(root) {
      const scope = root || document;
      const queryAll = (selector) => {
        const nodes = [];
        try {
          if (scope && scope.nodeType === 1 && scope.matches && scope.matches(selector)) {
            nodes.push(scope);
          }
        } catch (e) {}
        try {
          if (scope && scope.querySelectorAll) {
            nodes.push(...scope.querySelectorAll(selector));
          } else {
            nodes.push(...document.querySelectorAll(selector));
          }
        } catch (e) {}
        return nodes;
      };

      queryAll('[data-i18n]').forEach(el => {
        const key = el.getAttribute('data-i18n');
        if (key) {
          let params = null;
          const paramsAttr = el.getAttribute('data-i18n-params');
          if (paramsAttr) {
            try {
              params = JSON.parse(paramsAttr);
            } catch (e) {
              params = null;
            }
          }
          const translated = this.t(key, params || undefined);

          // Handle different element types
          if (el.tagName === 'INPUT') {
            if (el.type === 'text' || el.type === 'number') {
              // Don't change value, only placeholder
              return;
            }
          }

          const hasInteractiveChildren = el.querySelector && el.querySelector('a, input, select, textarea, button');
          const wantsHtml = el.hasAttribute('data-i18n-html') || /<\/?[a-z][\s\S]*>/i.test(translated);

          if (!hasInteractiveChildren && wantsHtml) {
            // Sanitize: reject dangerous HTML patterns to prevent XSS
            if (/(<script|onerror|onclick|onload|javascript:)/i.test(translated)) {
              el.textContent = translated;
            } else {
              el.innerHTML = translated;
            }
            return;
          }

          if (hasInteractiveChildren && el.childNodes.length > 1) {
            // Complex element with mixed content - replace only text nodes
            const textNodes = Array.from(el.childNodes).filter(node => node.nodeType === Node.TEXT_NODE);
            textNodes.forEach(node => {
              if (node.textContent.trim()) {
                node.textContent = translated;
              }
            });
            return;
          }

          el.textContent = translated;
        }
      });

      // Update placeholder attributes
      queryAll('[data-i18n-placeholder]').forEach(el => {
        const key = el.getAttribute('data-i18n-placeholder');
        if (key) {
          el.placeholder = this.t(key);
        }
      });

      // Update title attributes
      queryAll('[data-i18n-title]').forEach(el => {
        const key = el.getAttribute('data-i18n-title');
        if (key) {
          el.title = this.t(key);
        }
      });

      // Update value attributes (for buttons)
      queryAll('[data-i18n-value]').forEach(el => {
        const key = el.getAttribute('data-i18n-value');
        if (key) {
          el.value = this.t(key);
        }
      });

      // Update aria-label attributes
      queryAll('[data-i18n-aria]').forEach(el => {
        const key = el.getAttribute('data-i18n-aria');
        if (key) {
          el.setAttribute('aria-label', this.t(key));
        }
      });

      // Update alt attributes (images)
      queryAll('[data-i18n-alt]').forEach(el => {
        const key = el.getAttribute('data-i18n-alt');
        if (!key) return;
        let params = null;
        const paramsAttr = el.getAttribute('data-i18n-params');
        if (paramsAttr) {
          try {
            params = JSON.parse(paramsAttr);
          } catch (e) {
            params = null;
          }
        }
        el.setAttribute('alt', this.t(key, params || undefined));
      });
    }
  };

  // Auto-apply i18n on DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', () => {
      i18nModule.setLang(currentLang);
      i18nModule.applyI18n(document.body);
    });
  } else {
    i18nModule.setLang(currentLang);
    i18nModule.applyI18n(document.body);
  }

  // Export to global scope
  window.i18nModule = i18nModule;
})();
