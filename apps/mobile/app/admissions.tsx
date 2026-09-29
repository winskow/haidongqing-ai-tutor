import { useEffect, useMemo, useState } from 'react';
import { Alert, Linking, Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { Ionicons } from '@expo/vector-icons';
import { Screen } from '@/components/Screen';
import { Button } from '@/components/Button';
import { ChoiceChips } from '@/components/ChoiceChips';
import { Field } from '@/components/Field';
import { useAuth } from '@/context/AuthContext';
import { api } from '@/lib/api';
import { parseSubjectCombination, updateSubjectSelection } from '@haidongqing/contracts/subject-selection';
import type { AdmissionCoverageReport, AdmissionFeature, AdmissionHistoryResponse, AdmissionRecommendation, AdmissionRecommendationResponse, AdmissionScoreLinesResponse, AdmissionsHubResponse, ProvincePolicy } from '@/types';
import { colors, radius } from '@/theme';

const categoryColor = { 冲: '#B04A35', 稳: '#176B4D', 保: '#2C6687' } as const;
const featureIcons: Record<string, keyof typeof Ionicons.glyphMap> = {
  school: 'school-outline', book: 'book-outline', briefcase: 'briefcase-outline', calendar: 'calendar-outline',
  'trending-up': 'trending-up-outline', 'stats-chart': 'stats-chart-outline', checkbox: 'checkbox-outline',
  locate: 'locate-outline', ribbon: 'ribbon-outline', shield: 'shield-checkmark-outline',
  analytics: 'analytics-outline',
};
const coverageStatus = { covered: '已覆盖', partial: '部分覆盖', missing: '缺失' } as const;
const provinceCodes = [
  ['广东', 'GD'], ['江苏', 'JS'], ['山东', 'SD'], ['山西', 'SX'], ['河南', 'HA'], ['河北', 'HB'],
  ['北京', 'BJ'], ['上海', 'SH'], ['天津', 'TJ'],
  ['安徽', 'AH'], ['福建', 'FJ'], ['湖北', 'HU'], ['湖南', 'HN'],
  ['江西', 'JX'], ['辽宁', 'LN'],
  ['四川', 'SC'], ['陕西', 'SN'],
  ['吉林', 'JL'],
  ['黑龙江', 'HL'], ['云南', 'YN'], ['贵州', 'GZ'],
  ['广西', 'GX'], ['重庆', 'CQ'],
  ['海南', 'HI'], ['甘肃', 'GS'], ['青海', 'QH'], ['宁夏', 'NX'],
  ['西藏', 'XZ'], ['内蒙古', 'NM'], ['新疆', 'XJ'],
] as const;
const provinceCodeFromName = (province?: string) => provinceCodes.find(([name]) => province?.includes(name))?.[1] || 'ZJ';
const officialHistoryProvinceCodes = new Set(['ZJ', 'GD', 'JS', 'SD', 'BJ', 'SH', 'LN', 'HN', 'GX', 'JX', 'HU', 'HB', 'HL', 'HI', 'SX', 'GZ', 'CQ', 'NM', 'SN', 'XJ', 'TJ', 'NX', 'GS', 'AH', 'QH', 'YN', 'FJ', 'HA', 'SC']);
const officialNoRankProvinceCodes = new Set(['JS', 'BJ', 'SH', 'LN', 'HN', 'GX', 'HU', 'HB', 'HL', 'HI', 'SX', 'CQ', 'NM', 'XJ', 'TJ', 'NX', 'GS', 'QH', 'YN', 'FJ', 'HA', 'SC']);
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

export default function AdmissionsScreen() {
  const { token, profile } = useAuth();
  const initialProvinceCode = provinceCodeFromName(profile?.province);
  const [rank, setRank] = useState(profile?.rank?.toString() || '15000');
  const [subjects, setSubjects] = useState(profile?.subjectCombination || (['XZ', 'XJ'].includes(initialProvinceCode) ? '理科' : '物理、化学、生物'));
  const [keyword, setKeyword] = useState('');
  const [provinceCode, setProvinceCode] = useState(initialProvinceCode);
  const [policies, setPolicies] = useState<ProvincePolicy[]>([]);
  const [hub, setHub] = useState<AdmissionsHubResponse>();
  const [selectedCategory, setSelectedCategory] = useState('全部');
  const [result, setResult] = useState<AdmissionRecommendationResponse>();
  const [history, setHistory] = useState<AdmissionHistoryResponse>();
  const [scoreLines, setScoreLines] = useState<AdmissionScoreLinesResponse>();
  const [scoreLinesLoading, setScoreLinesLoading] = useState(false);
  const [coverage, setCoverage] = useState<AdmissionCoverageReport>();
  const [coverageLoading, setCoverageLoading] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!token) return;
    void api.getAdmissionProvinces(token).then(setPolicies).catch(() => undefined);
  }, [token]);

  useEffect(() => {
    if (!token) return;
    void api.getAdmissionsHub(token, provinceCode, selectedCategory).then(setHub).catch(() => undefined);
  }, [token, provinceCode, selectedCategory]);

  const selectProvince = (code: string) => {
    setProvinceCode(code);
    setSelectedCategory('全部');
    setResult(undefined);
    setHistory(undefined);
    setScoreLines(undefined);
    const policy = policies.find((item) => item.code === code);
    setSubjects(policy?.selectableSubjects.includes('文科') ? '理科' : '物理、化学、生物');
  };

  const openFeature = async (feature: AdmissionFeature) => {
    if (feature.status === 'planned') {
      Alert.alert(`${feature.title}正在建设`, `${feature.description}。入口已经预留，接入权威数据后会直接开放。`);
      return;
    }
    if (feature.key === 'data_coverage' && token) {
      setCoverageLoading(true);
      try { setCoverage(await api.getAdmissionCoverage(token)); }
      catch (reason) { Alert.alert('数据体检加载失败', reason instanceof Error ? reason.message : '请稍后重试'); }
      finally { setCoverageLoading(false); }
      return;
    }
    if (feature.key === 'batch_lines' && feature.status === 'active' && token) {
      setScoreLinesLoading(true);
      try {
        const response = await api.getAdmissionScoreLines(token, provinceCode);
        setScoreLines(response);
        if (!response.lines.length) Alert.alert('批次线暂未接入', response.notice);
      } catch (reason) {
        Alert.alert('批次线加载失败', reason instanceof Error ? reason.message : '请稍后重试');
      } finally { setScoreLinesLoading(false); }
      return;
    }
    if (feature.categoryFilter) {
      setSelectedCategory(feature.categoryFilter);
      return;
    }
    Alert.alert(feature.title, `${feature.description}。该能力已经与下方${hub?.policy.name || '当前省份'}候选池联动，请填写位次、选考科目或院校专业关键词。`);
  };

  const counts = useMemo(() => result?.recommendations.reduce((value, item) => {
    value[item.category] += 1; return value;
  }, { 冲: 0, 稳: 0, 保: 0 }) || { 冲: 0, 稳: 0, 保: 0 }, [result]);
  const provinceName = hub?.policy.name.replace(/(壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, '') || provinceCodes.find(([, code]) => code === provinceCode)?.[0] || '浙江';
  const officialSourceName = officialSourceNames[provinceCode] || '省级教育考试院';
  const provinceCoverage = coverage?.provinces.find((item) => item.provinceCode === provinceCode);

  const generate = async () => {
    if (!token) return;
    const numericRank = Number(rank);
    const selectedSubjects = parseSubjectCombination(subjects);
    if (!Number.isInteger(numericRank) || numericRank < 1) return Alert.alert('请填写正确的省内位次');
    if (!selectedSubjects.length) return Alert.alert('请至少填写一门选考科目');
    setLoading(true);
    try {
      const [recommendations, officialHistory] = await Promise.all([
        api.recommendAdmissions(token, {
          provinceCode, rank: numericRank, selectedSubjects,
          keyword: keyword.trim() || undefined, limit: 30,
        }),
        officialHistoryProvinceCodes.has(provinceCode) ? api.getAdmissionHistory(token, provinceCode, keyword.trim(), numericRank) : Promise.resolve(undefined),
      ]);
      setResult(recommendations);
      setHistory(officialHistory);
    } catch (reason) {
      Alert.alert('暂时无法生成', reason instanceof Error ? reason.message : '请稍后重试');
    } finally { setLoading(false); }
  };

  return <Screen>
    <View style={styles.hero}>
      <Text style={styles.kicker}>V0.44 · VERIFIED HISTORY</Text>
      <Text style={styles.title}>{hub?.policy.name || '全国31个内地省区市'}升学信息中心</Text>
      <Text style={styles.heroCopy}>全国31个内地省区市共用同一套志愿工具、官方资讯和 AI 学习闭环，省级规则由服务端动态切换。</Text>
    </View>

    <Text style={styles.provinceLabel}>选择高考省份</Text>
    <View style={styles.provinceTabs}>
      {policies.map((policy) => <Pressable key={policy.code} onPress={() => selectProvince(policy.code)} style={[styles.provinceTab, provinceCode === policy.code && styles.provinceTabActive]}>
        <Text style={[styles.provinceTabText, provinceCode === policy.code && styles.provinceTabTextActive]}>{policy.name.replace(/(壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, '')}</Text>
      </Pressable>)}
    </View>

    <View style={styles.sectionRow}><Text style={styles.sectionCompact}>升学工具</Text><Text style={styles.sectionHint}>可用、官方入口与建设中均明确标注</Text></View>
    <View style={styles.toolCard}>
      <View style={styles.toolGrid}>
        {hub?.features.map((feature) => <Pressable key={feature.key} style={styles.toolItem} onPress={() => void openFeature(feature)}>
          <View style={[styles.toolIcon, feature.status === 'planned' && styles.toolIconPlanned]}>
            <Ionicons name={featureIcons[feature.icon] || 'apps-outline'} size={22} color={feature.status === 'planned' ? colors.textMuted : colors.primary} />
          </View>
          <Text style={styles.toolTitle}>{feature.title}</Text>
          <Text style={[styles.toolStatus, feature.status === 'active' ? styles.statusActive : feature.status === 'official_reference' ? styles.statusOfficial : styles.statusPlanned]}>
            {feature.status === 'active' ? '可用' : feature.status === 'official_reference' ? '官方' : '建设中'}
          </Text>
        </Pressable>)}
      </View>
    </View>

    {coverageLoading ? <View style={styles.empty}><Text style={styles.muted}>正在生成全国数据缺口报告…</Text></View> : null}
    {coverage ? <View style={styles.coverageSection}>
      <View style={styles.sectionRow}><Text style={styles.sectionCompact}>全国数据体检</Text><Text style={styles.sectionHint}>{coverage.generatedAt}</Text></View>
      <View style={styles.coverageSummary}>
        <View style={styles.coverageMetric}><Text style={styles.coverageValue}>{coverage.basicCoveredProvinces}/{coverage.totalProvinces}</Text><Text style={styles.coverageLabel}>基础覆盖</Text></View>
        <View style={styles.coverageMetric}><Text style={styles.coverageValue}>{coverage.historyProvinces}</Text><Text style={styles.coverageLabel}>有投档历史</Text></View>
        <View style={styles.coverageMetric}><Text style={styles.coverageValue}>{coverage.scoreLineProvinces}</Text><Text style={styles.coverageLabel}>有批次线</Text></View>
        <View style={styles.coverageMetric}><Text style={styles.coverageValue}>{coverage.rankTableProvinces}</Text><Text style={styles.coverageLabel}>有一分一段</Text></View>
        <View style={styles.coverageMetric}><Text style={[styles.coverageValue, styles.coverageDanger]}>{coverage.officialRecommendationReadyProvinces}</Text><Text style={styles.coverageLabel}>真实推荐就绪</Text></View>
      </View>
      <View style={styles.auditNotice}><Ionicons name="alert-circle-outline" size={19} color={colors.danger} /><Text style={styles.auditNoticeText}>全国入口已覆盖不等于数据完整。真实推荐需同时具备投档历史、一分一段表和当年招生计划。</Text></View>
      {provinceCoverage ? <View style={styles.coverageCard}>
        <View style={styles.coverageHeader}><Text style={styles.policyTitle}>{provinceCoverage.provinceName}</Text><Text style={styles.coverageLatest}>{provinceCoverage.latestYear || '—'} 最新</Text></View>
        {provinceCoverage.dimensions.map((dimension) => <View style={styles.dimensionRow} key={dimension.key}>
          <View style={styles.dimensionText}><Text style={styles.dimensionLabel}>{dimension.label}</Text><Text style={styles.dimensionMeta}>{dimension.years.length ? dimension.years.join(' / ') : dimension.note}</Text></View>
          <Text style={[styles.dimensionStatus, dimension.status === 'covered' ? styles.dimensionCovered : dimension.status === 'partial' ? styles.dimensionPartial : styles.dimensionMissing]}>{coverageStatus[dimension.status]}</Text>
        </View>)}
        <Text style={styles.nextAction}>下一步：{provinceCoverage.nextAction}</Text>
      </View> : null}
      <Text style={styles.priorityText}>最高优先级：{coverage.provinces.filter((item) => item.coverageLevel === 'reference_only').map((item) => item.provinceName.replace(/(自治区|省|市)$/, '')).join('、')}补齐院校/专业组投档历史。</Text>
    </View> : null}

    {scoreLinesLoading ? <View style={styles.empty}><Text style={styles.muted}>正在核对官方分段线…</Text></View> : null}
    {scoreLines?.lines.length ? <View style={styles.scoreLinesSection}>
      <View style={styles.sectionRow}><Text style={styles.sectionCompact}>{provinceName}普通类官方批次线</Text><Text style={styles.sectionHint}>{scoreLines.years.join(' / ')}</Text></View>
      <View style={styles.officialNotice}><Ionicons name="shield-checkmark-outline" size={19} color={colors.primary} /><Text style={styles.officialNoticeText}>{scoreLines.notice}</Text></View>
      {scoreLines.years.map((year) => {
        const lines = scoreLines.lines.filter((item) => item.admissionYear === year);
        const source = scoreLines.sources.find((item) => item.admissionYear === year);
        return <View style={styles.scoreLineCard} key={year}>
          <View style={styles.scoreLineHeader}><Text style={styles.scoreLineYear}>{year}</Text><Text style={styles.scoreLineOfficial}>官方公开来源</Text></View>
          <View style={styles.scoreLineGrid}>{lines.map((line) => <View style={styles.scoreLineItem} key={line.id}><Text style={styles.scoreLineValue}>{line.score}</Text><Text style={styles.scoreLineName}>{line.lineName}</Text></View>)}</View>
          {source ? <Pressable onPress={() => void Linking.openURL(source.pageUrl)}><Text style={styles.link}>查看 {year} 官方原文 →</Text></Pressable> : null}
        </View>;
      })}
    </View> : null}

    <View style={styles.policyCard}>
      <View style={styles.policyTop}><Text style={styles.policyTitle}>{hub?.policy.name || '当前省份'}普通类</Text><Text style={styles.pilot}>试点</Text></View>
      <Text style={styles.muted}>{hub?.policy.choiceUnit || '院校＋专业'}作为一个志愿单位，最多 {hub?.policy.maxChoices || 80} 个志愿。</Text>
      {hub?.policy ? <Pressable onPress={() => void Linking.openURL(hub.policy.officialSourceUrl)}><Text style={styles.link}>查看{hub.policy.name}官方规则 →</Text></Pressable> : null}
    </View>

    <Text style={styles.section}>生成候选方案</Text>
    <Field label={`${hub?.policy.name || '省内'}位次`} value={rank} onChangeText={setRank} keyboardType="number-pad" placeholder="例如 15000" />
    <View style={styles.subjectField}>
      <Text style={styles.subjectLabel}>{hub?.policy.selectableSubjects.includes('文科') ? '科类（文科/理科）' : '选考科目'}</Text>
      {hub?.policy ? <ChoiceChips values={hub.policy.selectableSubjects} selected={parseSubjectCombination(subjects)} onChange={(subject) => setSubjects(updateSubjectSelection(subjects, subject, hub.policy.selectableSubjects, 3, hub.policy.subjectSelectionMode))} /> : <Text style={styles.muted}>正在加载当前省份的选科规则…</Text>}
      <Text style={styles.subjectHint}>{hub?.policy.subjectSelectionMode === 'arts_science' ? '选择一个科类，再次点击可取消。' : hub?.policy.subjectSelectionMode === 'three_plus_one_plus_two' ? `物理/历史二选一，再选两门；已选${parseSubjectCombination(subjects).length}门。` : `最多选择3门，已选${parseSubjectCombination(subjects).length}门；再次点击可取消。`}</Text>
    </View>
    <Field label="院校或专业关键词" optional value={keyword} onChangeText={setKeyword} placeholder="例如 计算机、师范" />
    <Button title="生成冲稳保候选池" loading={loading} onPress={() => void generate()} />

    {result ? <>
      <View style={styles.notice}><Ionicons name="information-circle-outline" size={20} color={colors.danger} /><Text style={styles.noticeText}>{result.dataNotice}</Text></View>
      <View style={styles.summary}>
        {(['冲', '稳', '保'] as const).map((category) => <View key={category} style={styles.summaryItem}>
          <Text style={[styles.summaryValue, { color: categoryColor[category] }]}>{counts[category]}</Text><Text style={styles.muted}>{category}</Text>
        </View>)}
      </View>
      <Text style={styles.section}>推荐结果</Text>
      {result.recommendations.map((item) => <ProgramCard key={item.program.id} value={item} />)}
      {!result.recommendations.length ? <View style={styles.empty}><Text style={styles.muted}>没有匹配结果，请调整关键词、位次或选考科目。</Text></View> : null}
    </> : null}

    {history ? <>
      <View style={styles.sectionRow}><Text style={styles.sectionCompact}>{provinceName}{history.years.length > 1 ? '近三年官方投档线' : '官方投档数据'}</Text><Text style={styles.sectionHint}>{history.total.toLocaleString()} 条匹配 · {history.years.join(' / ')}</Text></View>
      <View style={styles.officialNotice}><Ionicons name="shield-checkmark-outline" size={19} color={colors.primary} /><Text style={styles.officialNoticeText}>{history.notice}</Text></View>
      {history.results.map((item) => <View style={styles.historyCard} key={item.id}>
        <View style={styles.historyTop}><Text style={styles.historyYear}>{item.admissionYear} · {item.batch}</Text><Text style={styles.historyCode}>{item.universityCode}-{item.majorCode}</Text></View>
        <Text style={styles.university}>{item.universityName}</Text><Text style={styles.major}>{item.majorName}</Text>
        <View style={styles.historyMetrics}><Text style={styles.historyMetric}>分数线 {item.minScoreText ?? item.minScore ?? (['SD', 'SH'].includes(item.provinceCode) ? '官方未发布' : '—')}</Text><Text style={styles.historyMetric}>位次 {item.minRankText ?? item.minRank ?? (officialNoRankProvinceCodes.has(item.provinceCode) ? '官方未发布' : '未满')}</Text>{item.planCount !== undefined ? <Text style={styles.historyMetric}>计划 {item.planCount}</Text> : null}{item.admittedCount !== undefined ? <Text style={styles.historyMetric}>投档 {item.admittedCount}</Text> : null}</View>
        {item.tieBreaker ? <Text style={styles.tieBreaker}>补充口径：{item.tieBreaker}</Text> : null}
      </View>)}
      {history.sources[0] ? <Pressable onPress={() => void Linking.openURL(history.sources[0]!.pageUrl)}><Text style={styles.link}>查看{officialSourceName}官方来源 →</Text></Pressable> : null}
    </> : null}

    <View style={styles.sectionRow}><Text style={styles.sectionCompact}>升学资讯</Text><Text style={styles.sectionHint}>仅展示摘要，原文跳转官方来源</Text></View>
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.categoryList}>
      {hub?.categories.map((category) => <Pressable key={category} onPress={() => setSelectedCategory(category)} style={[styles.categoryTab, selectedCategory === category && styles.categoryTabActive]}>
        <Text style={[styles.categoryTabText, selectedCategory === category && styles.categoryTabTextActive]}>{category}</Text>
      </Pressable>)}
    </ScrollView>
    {hub?.articles.map((article) => <Pressable key={article.id} style={styles.articleCard} onPress={() => void Linking.openURL(article.sourceUrl)}>
      <View style={styles.articleMeta}>
        <Text style={styles.articleCategory}>{article.isPinned ? '置顶 · ' : ''}{article.category}</Text>
        <Text style={styles.articleDate}>{article.publishedAt || '持续更新'}</Text>
      </View>
      <Text style={styles.articleTitle}>{article.title}</Text>
      <Text style={styles.articleSummary}>{article.summary}</Text>
      <View style={styles.articleSourceRow}><Ionicons name="shield-checkmark-outline" size={13} color={colors.primary} /><Text style={styles.articleSource}>{article.sourceName} · 查看原文</Text></View>
    </Pressable>)}
    {hub && !hub.articles.length ? <View style={styles.empty}><Text style={styles.muted}>该频道的官方内容正在整理。</Text></View> : null}
  </Screen>;
}

function ProgramCard({ value }: { value: AdmissionRecommendation }) {
  const program = value.program;
  return <View style={styles.programCard}>
    <View style={styles.programTop}>
      <View style={[styles.category, { backgroundColor: categoryColor[value.category] }]}><Text style={styles.categoryText}>{value.category}</Text></View>
      <View style={styles.programMain}><Text style={styles.university}>{program.universityName}</Text><Text style={styles.major}>{program.majorName}</Text></View>
      <Text style={styles.rank}>参考位次{program.minRank || '—'}</Text>
    </View>
    <Text style={styles.rationale}>{value.rationale}</Text>
    <View style={styles.tags}>
      <Text style={styles.tag}>{program.city || '地区待补'}</Text><Text style={styles.tag}>{program.educationLevel}</Text>
      {program.choiceGroupCode ? <Text style={styles.tag}>专业组 {program.choiceGroupCode}</Text> : null}
      <Text style={styles.tag}>{program.requiredSubjects.length ? program.requiredSubjects.join('＋') : '选科不限'}</Text>
    </View>
    <Text style={styles.source}>{program.sourceLabel}</Text>
  </View>;
}

const styles = StyleSheet.create({
  hero: { backgroundColor: colors.primary, borderRadius: radius.lg, padding: 24, marginTop: 8, marginBottom: 16 },
  kicker: { color: '#B8CEC4', fontSize: 11, letterSpacing: 1.3 }, title: { color: colors.white, fontSize: 29, fontWeight: '800', marginTop: 8 },
  heroCopy: { color: '#C9D8D1', lineHeight: 21, marginTop: 10 }, policyCard: { backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: radius.md, padding: 18, marginBottom: 26, gap: 8 },
  provinceLabel: { color: colors.textMuted, fontSize: 11, fontWeight: '700', marginBottom: 8 }, provinceTabs: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 4 }, provinceTab: { width: '23%', alignItems: 'center', paddingVertical: 11, borderRadius: radius.md, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border }, provinceTabActive: { backgroundColor: colors.primary, borderColor: colors.primary }, provinceTabText: { color: colors.textMuted, fontWeight: '800', fontSize: 13 }, provinceTabTextActive: { color: colors.white },
  policyTop: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center' }, policyTitle: { color: colors.text, fontWeight: '800', fontSize: 17 }, pilot: { color: colors.primary, backgroundColor: colors.primarySoft, paddingHorizontal: 9, paddingVertical: 4, borderRadius: radius.pill, fontSize: 11, fontWeight: '700' },
  link: { color: colors.primary, fontWeight: '700', fontSize: 12 }, section: { color: colors.text, fontWeight: '800', fontSize: 19, marginTop: 24, marginBottom: 14 },
  subjectField: { gap: 10, marginBottom: 20 }, subjectLabel: { color: colors.text, fontSize: 14, fontWeight: '600' }, subjectHint: { color: colors.textMuted, fontSize: 12, lineHeight: 18 },
  sectionRow: { flexDirection: 'row', alignItems: 'baseline', justifyContent: 'space-between', marginTop: 22, marginBottom: 12, gap: 12 }, sectionCompact: { color: colors.text, fontWeight: '800', fontSize: 19 }, sectionHint: { color: colors.textMuted, fontSize: 10, flex: 1, textAlign: 'right' },
  toolCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, paddingVertical: 14, paddingHorizontal: 8 }, toolGrid: { flexDirection: 'row', flexWrap: 'wrap' }, toolItem: { width: '20%', alignItems: 'center', paddingHorizontal: 2, paddingVertical: 8 }, toolIcon: { width: 42, height: 42, borderRadius: 14, backgroundColor: colors.primarySoft, alignItems: 'center', justifyContent: 'center' }, toolIconPlanned: { backgroundColor: colors.surfaceMuted }, toolTitle: { color: colors.text, fontSize: 11, fontWeight: '700', marginTop: 7, textAlign: 'center' }, toolStatus: { fontSize: 8, marginTop: 3 }, statusActive: { color: colors.primary }, statusOfficial: { color: '#2C6687' }, statusPlanned: { color: colors.textMuted },
  coverageSection: { marginBottom: 8 }, coverageSummary: { flexDirection: 'row', flexWrap: 'wrap', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, marginBottom: 10 }, coverageMetric: { width: '50%', alignItems: 'center', paddingVertical: 14 }, coverageValue: { color: colors.primary, fontSize: 22, fontWeight: '800' }, coverageDanger: { color: colors.danger }, coverageLabel: { color: colors.textMuted, fontSize: 10, marginTop: 3 },
  auditNotice: { flexDirection: 'row', gap: 9, backgroundColor: '#FAEDEA', borderRadius: radius.md, padding: 14, marginBottom: 10 }, auditNoticeText: { flex: 1, color: colors.danger, fontSize: 11, lineHeight: 18 }, coverageCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 16 }, coverageHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 8 }, coverageLatest: { color: colors.primary, fontSize: 10, fontWeight: '700' }, dimensionRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 9, borderTopWidth: 1, borderTopColor: colors.border }, dimensionText: { flex: 1, paddingRight: 8 }, dimensionLabel: { color: colors.text, fontWeight: '700', fontSize: 12 }, dimensionMeta: { color: colors.textMuted, fontSize: 9, lineHeight: 14, marginTop: 2 }, dimensionStatus: { fontSize: 9, fontWeight: '800', paddingHorizontal: 8, paddingVertical: 4, borderRadius: radius.pill }, dimensionCovered: { color: colors.primary, backgroundColor: colors.primarySoft }, dimensionPartial: { color: '#8A5A16', backgroundColor: '#F7EEDB' }, dimensionMissing: { color: colors.danger, backgroundColor: '#FAEDEA' }, nextAction: { color: colors.textMuted, fontSize: 11, lineHeight: 18, marginTop: 10 }, priorityText: { color: colors.danger, fontSize: 10, lineHeight: 17, marginTop: 9 },
  muted: { color: colors.textMuted, fontSize: 12, lineHeight: 19 }, notice: { flexDirection: 'row', gap: 10, backgroundColor: '#FAEDEA', borderRadius: radius.md, padding: 15, marginTop: 20 }, noticeText: { flex: 1, color: colors.danger, fontSize: 12, lineHeight: 19 },
  officialNotice: { flexDirection: 'row', gap: 9, backgroundColor: colors.primarySoft, borderRadius: radius.md, padding: 14, marginBottom: 12 }, officialNoticeText: { flex: 1, color: colors.primary, fontSize: 11, lineHeight: 18 },
  historyCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 15, marginBottom: 10 }, historyTop: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 8 }, historyYear: { color: colors.primary, fontWeight: '800', fontSize: 11 }, historyCode: { color: colors.textMuted, fontSize: 10 }, historyMetrics: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginTop: 10 }, historyMetric: { color: colors.textMuted, backgroundColor: colors.surfaceMuted, borderRadius: radius.pill, paddingHorizontal: 9, paddingVertical: 5, fontSize: 10 },
  tieBreaker: { color: colors.textMuted, fontSize: 10, lineHeight: 17, marginTop: 9 },
  scoreLinesSection: { marginBottom: 8 }, scoreLineCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 16, marginBottom: 10 },
  scoreLineHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 13 }, scoreLineYear: { color: colors.text, fontSize: 18, fontWeight: '800' }, scoreLineOfficial: { color: colors.primary, fontSize: 10, fontWeight: '700' },
  scoreLineGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: 8, marginBottom: 12 }, scoreLineItem: { width: '31%', backgroundColor: colors.surfaceMuted, borderRadius: radius.md, paddingVertical: 12, alignItems: 'center' }, scoreLineValue: { color: colors.primary, fontSize: 23, fontWeight: '800' }, scoreLineName: { color: colors.textMuted, fontSize: 9, textAlign: 'center', marginTop: 4 },
  summary: { flexDirection: 'row', backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, marginTop: 14 }, summaryItem: { flex: 1, alignItems: 'center', paddingVertical: 14 }, summaryValue: { fontSize: 24, fontWeight: '800' },
  programCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 17, marginBottom: 12 }, programTop: { flexDirection: 'row', alignItems: 'flex-start', gap: 11 },
  category: { width: 34, height: 34, borderRadius: 11, alignItems: 'center', justifyContent: 'center' }, categoryText: { color: colors.white, fontWeight: '800' }, programMain: { flex: 1 }, university: { color: colors.text, fontWeight: '800', fontSize: 15 }, major: { color: colors.primary, fontWeight: '700', marginTop: 4 }, rank: { color: colors.textMuted, fontSize: 10 }, rationale: { color: colors.textMuted, fontSize: 12, lineHeight: 19, marginTop: 12 },
  tags: { flexDirection: 'row', flexWrap: 'wrap', gap: 6, marginTop: 11 }, tag: { backgroundColor: colors.surfaceMuted, color: colors.textMuted, borderRadius: radius.pill, paddingHorizontal: 9, paddingVertical: 4, fontSize: 10 }, source: { color: colors.danger, fontSize: 9, marginTop: 11 }, empty: { padding: 20, backgroundColor: colors.surface, borderRadius: radius.md, alignItems: 'center', marginBottom: 20 },
  categoryList: { gap: 8, paddingBottom: 13 }, categoryTab: { borderRadius: radius.pill, paddingHorizontal: 14, paddingVertical: 8, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border }, categoryTabActive: { backgroundColor: colors.primary, borderColor: colors.primary }, categoryTabText: { color: colors.textMuted, fontSize: 12, fontWeight: '700' }, categoryTabTextActive: { color: colors.white }, articleCard: { backgroundColor: colors.surface, borderRadius: radius.md, borderWidth: 1, borderColor: colors.border, padding: 17, marginBottom: 12 }, articleMeta: { flexDirection: 'row', justifyContent: 'space-between', gap: 10 }, articleCategory: { color: colors.danger, fontSize: 10, fontWeight: '800' }, articleDate: { color: colors.textMuted, fontSize: 10 }, articleTitle: { color: colors.text, fontWeight: '800', fontSize: 16, lineHeight: 23, marginTop: 9 }, articleSummary: { color: colors.textMuted, fontSize: 12, lineHeight: 19, marginTop: 7 }, articleSourceRow: { flexDirection: 'row', alignItems: 'center', gap: 5, marginTop: 11 }, articleSource: { color: colors.primary, fontSize: 10, fontWeight: '700' },
});
