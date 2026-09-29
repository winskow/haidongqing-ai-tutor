import { Button, Input, ScrollView, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useState } from 'react';
import { parseSubjectCombination, updateSubjectSelection } from '@haidongqing/contracts/subject-selection';
import type { AdmissionCoverageReport, AdmissionFeature, AdmissionHistoryResponse, AdmissionRecommendationResponse, AdmissionScoreLinesResponse, AdmissionsHubResponse, ProvincePolicy } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const featureMarks: Record<string, string> = {
  universities: '校', majors: '专', employment: '业', early_batch: '早', rank: '位',
  batch_lines: '线', subjects: '科', major_fit: '测', strong_base: '强', military: '军',
  data_coverage: '检',
};
const coverageStatus = { covered: '已覆盖', partial: '部分覆盖', missing: '缺失' } as const;
const officialHistoryProvinceCodes = new Set(['ZJ', 'GD', 'JS', 'SD', 'BJ', 'SH', 'LN', 'HN', 'GX', 'JX', 'HU', 'HB', 'HL', 'HI', 'SX', 'GZ', 'CQ', 'NM', 'SN', 'XJ', 'TJ', 'NX', 'GS', 'AH', 'QH', 'YN', 'FJ', 'HA', 'SC']);
const officialNoRankProvinceCodes = new Set(['JS', 'BJ', 'SH', 'LN', 'HN', 'GX', 'HU', 'HB', 'HL', 'HI', 'SX', 'CQ', 'NM', 'XJ', 'TJ', 'NX', 'GS', 'QH', 'YN', 'FJ', 'HA', 'SC']);
const officialProvinceNames: Record<string, string> = {
  ZJ: '浙江', GD: '广东', JS: '江苏', SD: '山东', BJ: '北京', SH: '上海', LN: '辽宁', HN: '湖南', GX: '广西', JX: '江西', HU: '湖北', HB: '河北', HL: '黑龙江', HI: '海南', SX: '山西', GZ: '贵州', CQ: '重庆', NM: '内蒙古', SN: '陕西', XJ: '新疆', TJ: '天津', NX: '宁夏', GS: '甘肃', AH: '安徽', QH: '青海', YN: '云南', FJ: '福建', HA: '河南', SC: '四川',
};
const officialSourceNames: Record<string, string> = {
  ZJ: '浙江省教育考试院',
  GD: '广东省教育考试院',
  JS: '江苏省教育考试院',
  SD: '山东省教育招生考试院',
  BJ: '北京教育考试院',
  SH: '上海市教育考试院',
  LN: '辽宁招生考试之窗',
  HN: '湖南省教育考试院',
  GX: '广西招生考试院',
  JX: '江西省教育考试院',
  HU: '湖北省教育厅（省招办）',
  HB: '河北省教育考试院',
  HL: '黑龙江省招生考试院',
  HI: '海南省考试局',
  SX: '山西省招生考试管理中心',
  GZ: '贵州省招生考试院',
  CQ: '重庆市教育考试院',
  NM: '内蒙古自治区教育考试院',
  SN: '陕西省教育考试院',
  XJ: '新疆教育考试院',
  TJ: '天津市教育招生考试院',
  NX: '宁夏教育考试院',
  GS: '甘肃省教育考试院',
  AH: '安徽省教育厅（考试院）',
  QH: '青海省教育招生考试院',
  YN: '云南省招生考试院',
  FJ: '福建省教育考试院',
  HA: '河南省招生办公室',
  SC: '四川省教育考试院',
};

export default function AdmissionsPage() {
  const [rank, setRank] = useState('15000');
  const [subjects, setSubjects] = useState('物理、化学、生物');
  const [keyword, setKeyword] = useState('');
  const [provinceCode, setProvinceCode] = useState('ZJ');
  const [policies, setPolicies] = useState<ProvincePolicy[]>([]);
  const [hub, setHub] = useState<AdmissionsHubResponse | null>(null);
  const [selectedCategory, setSelectedCategory] = useState('全部');
  const [result, setResult] = useState<AdmissionRecommendationResponse | null>(null);
  const [history, setHistory] = useState<AdmissionHistoryResponse | null>(null);
  const [scoreLines, setScoreLines] = useState<AdmissionScoreLinesResponse | null>(null);
  const [scoreLinesLoading, setScoreLinesLoading] = useState(false);
  const [coverage, setCoverage] = useState<AdmissionCoverageReport | null>(null);
  const [coverageLoading, setCoverageLoading] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useDidShow(() => {
    const token = session.getToken();
    if (!token) { void Taro.switchTab({ url: '/pages/home/index' }); return; }
    void api.getAdmissionProvinces(token).then(setPolicies).catch(() => setError('省份规则暂时无法加载'));
    void api.getAdmissionsHub(token, provinceCode, selectedCategory).then(setHub).catch(() => setError('升学资讯暂时无法加载'));
  });

  const selectProvince = async (code: string) => {
    const token = session.getToken();
    if (!token) return;
    setProvinceCode(code); setSelectedCategory('全部'); setResult(null); setHistory(null); setScoreLines(null); setError('');
    const policy = policies.find((item) => item.code === code);
    setSubjects(policy?.selectableSubjects.includes('文科') ? '理科' : '物理、化学、生物');
    try { setHub(await api.getAdmissionsHub(token, code, '全部')); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '省份切换失败'); }
  };

  const selectCategory = async (category: string) => {
    const token = session.getToken();
    if (!token) return;
    setSelectedCategory(category);
    try { setHub(await api.getAdmissionsHub(token, provinceCode, category)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '资讯加载失败'); }
  };

  const openFeature = async (feature: AdmissionFeature) => {
    if (feature.status === 'planned') {
      void Taro.showModal({ title: `${feature.title}正在建设`, content: `${feature.description}。入口已预留，权威数据准备完成后开放。`, showCancel: false });
      return;
    }
    if (feature.key === 'data_coverage') {
      const token = session.getToken();
      if (!token) return;
      setCoverageLoading(true); setError('');
      try { setCoverage(await api.getAdmissionCoverage(token)); }
      catch (reason) { setError(reason instanceof Error ? reason.message : '数据体检加载失败'); }
      finally { setCoverageLoading(false); }
      return;
    }
    if (feature.key === 'batch_lines' && feature.status === 'active') {
      const token = session.getToken();
      if (!token) return;
      setScoreLinesLoading(true); setError('');
      try {
        const response = await api.getAdmissionScoreLines(token, provinceCode);
        setScoreLines(response);
        if (!response.lines.length) setError(response.notice);
      } catch (reason) {
        setError(reason instanceof Error ? reason.message : '批次线加载失败');
      } finally { setScoreLinesLoading(false); }
      return;
    }
    if (feature.categoryFilter) { void selectCategory(feature.categoryFilter); return; }
    void Taro.showModal({ title: feature.title, content: `${feature.description}。请使用下方${hub?.policy.name || '当前省份'}候选池填写位次、选考科目或关键词。`, showCancel: false });
  };

  const openArticle = (url: string) => {
    void Taro.setClipboardData({ data: url }).then(() => Taro.showToast({ title: '官方原文链接已复制', icon: 'none' }));
  };

  const generate = async () => {
    const token = session.getToken();
    const numericRank = Number(rank);
    const selectedSubjects = parseSubjectCombination(subjects);
    if (!token) return Taro.showToast({ title: '请先登录', icon: 'none' });
    if (!Number.isInteger(numericRank) || numericRank < 1) return Taro.showToast({ title: '请填写正确位次', icon: 'none' });
    if (!selectedSubjects.length) return Taro.showToast({ title: '请填写选考科目', icon: 'none' });
    setLoading(true); setError('');
    try {
      const [recommendations, officialHistory] = await Promise.all([
        api.recommendAdmissions(token, { provinceCode, rank: numericRank, selectedSubjects, keyword: keyword.trim() || undefined }),
        officialHistoryProvinceCodes.has(provinceCode) ? api.getAdmissionHistory(token, provinceCode, keyword.trim(), numericRank) : Promise.resolve(null),
      ]);
      setResult(recommendations); setHistory(officialHistory);
    }
    catch (reason) { setError(reason instanceof Error ? reason.message : '生成失败'); }
    finally { setLoading(false); }
  };

  const counts = result?.recommendations.reduce((value, item) => {
    value[item.category] += 1; return value;
  }, { 冲: 0, 稳: 0, 保: 0 }) || { 冲: 0, 稳: 0, 保: 0 };
  const provinceName = hub?.policy.name.replace(/(壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, '') || officialProvinceNames[provinceCode] || '浙江';
  const officialSourceName = officialSourceNames[provinceCode] || '省级教育考试院';
  const provinceCoverage = coverage?.provinces.find((item) => item.provinceCode === provinceCode);

  return <View className='page'>
    <View className='hero'>
      <Text className='eyebrow'>V0.44 · VERIFIED HISTORY</Text>
      <Text className='title'>{hub?.policy.name || '全国31个内地省区市'}升学信息中心</Text>
      <Text className='heroCopy'>全国31个内地省区市共用一套工具、资讯和 AI 学习闭环，省级规则由服务端动态切换。</Text>
    </View>
    <Text className='provinceLabel'>选择高考省份</Text>
    <View className='provinceTabs'>{policies.map((policy) => <View key={policy.code} className={`provinceTab ${provinceCode === policy.code ? 'provinceTabActive' : ''}`} onClick={() => void selectProvince(policy.code)}><Text>{policy.name.replace(/(壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, '')}</Text></View>)}</View>
    <View className='sectionHead'><Text className='sectionTitle compact'>升学工具</Text><Text className='sectionNote'>状态清晰标注</Text></View>
    <View className='tools card'>
      {hub?.features.map((feature) => <View className='tool' key={feature.key} onClick={() => void openFeature(feature)}>
        <View className={`toolIcon ${feature.status === 'planned' ? 'toolIconPlanned' : ''}`}><Text>{featureMarks[feature.key] || '升'}</Text></View>
        <Text className='toolTitle'>{feature.title}</Text>
        <Text className={`toolStatus status-${feature.status}`}>{feature.status === 'active' ? '可用' : feature.status === 'official_reference' ? '官方' : '建设中'}</Text>
      </View>)}
    </View>
    {coverageLoading ? <View className='card muted coverageLoading'>正在生成全国数据缺口报告…</View> : null}
    {coverage ? <View className='coverageSection'>
      <View className='sectionHead'><Text className='sectionTitle compact'>全国数据体检</Text><Text className='sectionNote'>{coverage.generatedAt}</Text></View>
      <View className='coverageSummary card'>
        <View className='coverageMetric'><Text className='coverageValue'>{coverage.basicCoveredProvinces}/{coverage.totalProvinces}</Text><Text className='coverageLabel'>基础覆盖</Text></View>
        <View className='coverageMetric'><Text className='coverageValue'>{coverage.historyProvinces}</Text><Text className='coverageLabel'>有投档历史</Text></View>
        <View className='coverageMetric'><Text className='coverageValue'>{coverage.scoreLineProvinces}</Text><Text className='coverageLabel'>有批次线</Text></View>
        <View className='coverageMetric'><Text className='coverageValue'>{coverage.rankTableProvinces}</Text><Text className='coverageLabel'>有一分一段</Text></View>
        <View className='coverageMetric'><Text className='coverageValue coverageDanger'>{coverage.officialRecommendationReadyProvinces}</Text><Text className='coverageLabel'>真实推荐就绪</Text></View>
      </View>
      <View className='auditNotice'>! 全国入口已覆盖不等于数据完整。真实推荐需同时具备投档历史、一分一段表和当年招生计划。</View>
      {provinceCoverage ? <View className='coverageCard card'>
        <View className='coverageHeader'><Text className='cardTitle'>{provinceCoverage.provinceName}</Text><Text className='coverageLatest'>{provinceCoverage.latestYear || '—'} 最新</Text></View>
        {provinceCoverage.dimensions.map((dimension) => <View className='dimensionRow' key={dimension.key}>
          <View className='dimensionText'><Text className='dimensionLabel'>{dimension.label}</Text><Text className='dimensionMeta'>{dimension.years.length ? dimension.years.join(' / ') : dimension.note}</Text></View>
          <Text className={`dimensionStatus dimension-${dimension.status}`}>{coverageStatus[dimension.status]}</Text>
        </View>)}
        <Text className='nextAction'>下一步：{provinceCoverage.nextAction}</Text>
      </View> : null}
      <Text className='priorityText'>最高优先级：{coverage.provinces.filter((item) => item.coverageLevel === 'reference_only').map((item) => item.provinceName.replace(/(自治区|省|市)$/, '')).join('、')}补齐院校/专业组投档历史。</Text>
    </View> : null}
    {scoreLinesLoading ? <View className='card muted scoreLinesLoading'>正在核对官方分段线…</View> : null}
    {scoreLines?.lines.length ? <View className='scoreLinesSection'>
      <View className='sectionHead'><Text className='sectionTitle compact'>{provinceName}普通类官方批次线</Text><Text className='sectionNote'>{scoreLines.years.join(' / ')}</Text></View>
      <View className='officialNotice'>✓ {scoreLines.notice}</View>
      {scoreLines.years.map((year) => {
        const lines = scoreLines.lines.filter((item) => item.admissionYear === year);
        const source = scoreLines.sources.find((item) => item.admissionYear === year);
        return <View className='scoreLine card' key={year}>
          <View className='scoreLineHeader'><Text className='scoreLineYear'>{year}</Text><Text className='scoreLineOfficial'>官方公开来源</Text></View>
          <View className='scoreLineGrid'>{lines.map((line) => <View className='scoreLineItem' key={line.id}><Text className='scoreLineValue'>{line.score}</Text><Text className='scoreLineName'>{line.lineName}</Text></View>)}</View>
          {source ? <View className='officialLink' onClick={() => openArticle(source.pageUrl)}>查看 {year} 官方原文 · 点击复制链接</View> : null}
        </View>;
      })}
    </View> : null}
    <View className='policy card'>
      <View className='row'><Text className='cardTitle'>{hub?.policy.name || '当前省份'}普通类</Text><Text className='pilot'>试点</Text></View>
      <Text className='muted'>{hub?.policy.choiceUnit || '院校＋专业'}为一个志愿单位，最多 {hub?.policy.maxChoices || 80} 个。</Text>
    </View>
    <Text className='label'>{hub?.policy.name || '省内'}位次</Text>
    <Input className='input' type='number' value={rank} onInput={(event) => setRank(event.detail.value)} placeholder='例如 15000' />
    <Text className='label'>{hub?.policy.selectableSubjects.includes('文科') ? '科类（文科/理科）' : '选考科目'}</Text>
    {hub?.policy ? <><View className='subjectOptions'>{hub.policy.selectableSubjects.map((subject) => <View key={subject} className={`subjectChip ${parseSubjectCombination(subjects).includes(subject) ? 'subjectChipActive' : ''}`} onClick={() => setSubjects(updateSubjectSelection(subjects, subject, hub.policy.selectableSubjects, 3, hub.policy.subjectSelectionMode))}>{subject}</View>)}</View><Text className='subjectHint'>{hub.policy.subjectSelectionMode === 'arts_science' ? '选择一个科类，再次点击可取消。' : hub.policy.subjectSelectionMode === 'three_plus_one_plus_two' ? `物理/历史二选一，再选两门；已选${parseSubjectCombination(subjects).length}门。` : `最多选择3门，已选${parseSubjectCombination(subjects).length}门；再次点击可取消。`}</Text></> : <Text className='subjectHint'>正在加载当前省份的选科规则…</Text>}
    <Text className='label'>院校或专业关键词（选填）</Text>
    <Input className='input' value={keyword} onInput={(event) => setKeyword(event.detail.value)} placeholder='例如 计算机、师范' />
    <Button className='primary' loading={loading} onClick={generate}>生成冲稳保候选池</Button>
    {error ? <Text className='error'>{error}</Text> : null}
    {result ? <>
      <View className='notice'><Text>{result.dataNotice}</Text></View>
      <View className='summary card'>
        {(['冲', '稳', '保'] as const).map((category) => <View className='summaryItem' key={category}>
          <Text className={`summaryValue category-${category}`}>{counts[category]}</Text><Text className='muted'>{category}</Text>
        </View>)}
      </View>
      <Text className='sectionTitle'>推荐结果</Text>
      {result.recommendations.map((item) => <View className='program card' key={item.program.id}>
        <View className='programTop'>
          <Text className={`badge badge-${item.category}`}>{item.category}</Text>
          <View className='programMain'><Text className='university'>{item.program.universityName}</Text><Text className='major'>{item.program.majorName}</Text></View>
          <Text className='rank'>位次 {item.program.minRank || '—'}</Text>
        </View>
        <Text className='rationale'>{item.rationale}</Text>
        <Text className='source'>{item.program.choiceGroupCode ? `专业组 ${item.program.choiceGroupCode} · ` : ''}{item.program.sourceLabel}</Text>
      </View>)}
      {!result.recommendations.length ? <View className='card muted'>没有匹配结果，请调整输入条件。</View> : null}
    </> : null}
    {history ? <>
      <View className='sectionHead historyHead'><Text className='sectionTitle compact'>{provinceName}{history.years.length > 1 ? '近三年官方投档线' : '官方投档数据'}</Text><Text className='sectionNote'>{history.total} 条匹配 · {history.years.join(' / ')}</Text></View>
      <View className='officialNotice'>✓ {history.notice}</View>
      {history.results.map((item) => <View className='history card' key={item.id}>
        <View className='historyTop'><Text className='historyYear'>{item.admissionYear} · {item.batch}</Text><Text className='historyCode'>{item.universityCode}-{item.majorCode}</Text></View>
        <Text className='university'>{item.universityName}</Text><Text className='major'>{item.majorName}</Text>
        <View className='historyMetrics'><Text>分数线 {item.minScoreText ?? item.minScore ?? (['SD', 'SH'].includes(item.provinceCode) ? '官方未发布' : '—')}</Text><Text>位次 {item.minRankText ?? item.minRank ?? (officialNoRankProvinceCodes.has(item.provinceCode) ? '官方未发布' : '未满')}</Text>{item.planCount !== undefined ? <Text>计划 {item.planCount}</Text> : null}{item.admittedCount !== undefined ? <Text>投档 {item.admittedCount}</Text> : null}</View>
        {item.tieBreaker ? <Text className='tieBreaker'>补充口径：{item.tieBreaker}</Text> : null}
      </View>)}
      {history.sources[0] ? <View className='officialLink' onClick={() => openArticle(history.sources[0]!.pageUrl)}>{officialSourceName}官方来源 · 点击复制链接</View> : null}
    </> : null}
    <View className='sectionHead newsHead'><Text className='sectionTitle compact'>升学资讯</Text><Text className='sectionNote'>官方来源</Text></View>
    <ScrollView className='categoryScroll' scrollX enhanced showScrollbar={false}>
      <View className='categories'>{hub?.categories.map((category) => <View key={category} className={`categoryTab ${selectedCategory === category ? 'categoryTabActive' : ''}`} onClick={() => void selectCategory(category)}><Text>{category}</Text></View>)}</View>
    </ScrollView>
    {hub?.articles.map((article) => <View className='article card' key={article.id} onClick={() => openArticle(article.sourceUrl)}>
      <View className='articleMeta'><Text className='articleCategory'>{article.isPinned ? '置顶 · ' : ''}{article.category}</Text><Text className='articleDate'>{article.publishedAt || '持续更新'}</Text></View>
      <Text className='articleTitle'>{article.title}</Text>
      <Text className='articleSummary'>{article.summary}</Text>
      <Text className='articleSource'>✓ {article.sourceName} · 点击复制官方原文链接</Text>
    </View>)}
    {hub && !hub.articles.length ? <View className='card muted'>该频道的官方内容正在整理。</View> : null}
  </View>;
}
