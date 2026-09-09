import { Button, Picker, Text, View } from '@tarojs/components';
import Taro, { useLoad } from '@tarojs/taro';
import { useState } from 'react';
import type { AgeGroup, LegalConsentStatus, LegalPolicyBundle } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const ageGroups: AgeGroup[] = ['adult', 'minor_14_plus', 'minor_under_14'];
const ageLabels: Record<AgeGroup, string> = {
  adult: '已满18周岁', minor_14_plus: '14至17周岁', minor_under_14: '未满14周岁',
};

export default function LegalConsentPage() {
  const hasSession = Boolean(session.getToken());
  const [policies, setPolicies] = useState<LegalPolicyBundle | null>(null);
  const [consent, setConsent] = useState<LegalConsentStatus | null>(null);
  const [ageGroup, setAgeGroup] = useState<AgeGroup>('minor_14_plus');
  const [guardianConfirmed, setGuardianConfirmed] = useState(false);
  const [aiDataConsent, setAiDataConsent] = useState(false);
  const [accepted, setAccepted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useLoad(() => {
    const token = session.getToken();
    void Promise.all([api.getLegalPolicies(), token ? api.getLegalConsent(token) : Promise.resolve(null)])
      .then(([nextPolicies, nextConsent]) => {
        setPolicies(nextPolicies); setConsent(nextConsent);
        if (nextConsent?.ageGroup) setAgeGroup(nextConsent.ageGroup);
        if (nextConsent?.accepted && !nextConsent.requiresRenewal) {
          setAccepted(true); setGuardianConfirmed(nextConsent.guardianConfirmed); setAiDataConsent(nextConsent.aiDataConsent);
        }
      })
      .catch((reason) => setError(reason instanceof Error ? reason.message : '协议加载失败'));
  });

  const save = async () => {
    if (!accepted) { setError('请阅读并同意全部协议'); return; }
    if (ageGroup === 'minor_under_14' && !guardianConfirmed) { setError('未满14周岁用户需要监护人阅读并确认'); return; }
    const token = session.getToken();
    const policyVersion = policies?.documents[0]?.version;
    if (!token || !policyVersion) { setError('登录或协议版本已失效，请重新进入'); return; }
    setLoading(true); setError('');
    try {
      await api.saveLegalConsent(token, policyVersion, ageGroup, guardianConfirmed, ageGroup === 'minor_under_14' ? false : aiDataConsent);
      await Taro.switchTab({ url: '/pages/home/index' });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '同意记录保存失败');
    } finally { setLoading(false); }
  };

  const logout = async () => {
    session.clear();
    await Taro.switchTab({ url: '/pages/home/index' });
  };

  return <View className='page'>
    <Text className='eyebrow'>协议与隐私</Text>
    <Text className='title'>先了解，再继续</Text>
    <Text className='copy'>我们按统一版本记录你的选择；协议发生重大变化时会重新征求同意。</Text>
    {policies && !policies.productionReady ? <View className='warning'><Text className='warningTitle'>开发环境提示</Text><Text className='warningCopy'>正式运营主体和隐私邮箱尚未配置，本版本不能直接提交审核。</Text></View> : null}

    {hasSession ? <View className='field'>
      <Text className='label'>你的年龄范围</Text>
      <Picker mode='selector' range={ageGroups.map((item) => ageLabels[item])} value={ageGroups.indexOf(ageGroup)} onChange={(event) => { setAgeGroup(ageGroups[Number(event.detail.value)] || 'minor_14_plus'); setGuardianConfirmed(false); setAiDataConsent(false); }}>
        <View className='picker'>{ageLabels[ageGroup]}<Text>⌄</Text></View>
      </Picker>
    </View> : null}

    {(policies?.documents || []).map((document) => <View className='document' key={document.key}>
      <Text className='documentTitle'>{document.title}</Text>
      <Text className='version'>版本 {document.version} · 生效日期 {document.effectiveDate}</Text>
      {document.sections.map((section) => <View className='section' key={section.heading}>
        <Text className='sectionTitle'>{section.heading}</Text>
        <Text className='sectionBody'>{section.body}</Text>
      </View>)}
    </View>)}

    {hasSession && ageGroup === 'minor_under_14' ? <Button className={guardianConfirmed ? 'check active' : 'check'} onClick={() => setGuardianConfirmed((value) => !value)}>{guardianConfirmed ? '✓ ' : ''}监护人已经阅读并同意未成年人保护规则</Button> : null}
    {hasSession ? <Button className={accepted ? 'check active' : 'check'} onClick={() => setAccepted((value) => !value)}>{accepted ? '✓ ' : ''}我已阅读并同意全部四份协议</Button> : null}
    {hasSession && ageGroup === 'minor_under_14' ? <View className='aiNotice'><Text className='aiNoticeTitle'>AI Tutor 暂不开放</Text><Text className='aiNoticeCopy'>首发版本不向未满14周岁用户发送数据到第三方 AI；其他学习与升学信息功能仍可使用。</Text></View> : null}
    {hasSession && ageGroup !== 'minor_under_14' ? <Button className={aiDataConsent ? 'check active' : 'check'} onClick={() => setAiDataConsent((value) => !value)}>{aiDataConsent ? '✓ ' : ''}我单独同意将本次问题和生成回答所必需的去标识化学习信息发送给 {policies?.aiProviderName || '已披露的 AI 服务商'}；不同意仍可使用非 AI 功能</Button> : null}
    {error ? <Text className='error'>{error}</Text> : null}
    {hasSession ? <Button className='primary' loading={loading} disabled={!policies} onClick={save}>同意并继续</Button> : <Button className='primary' onClick={() => Taro.navigateBack()}>阅读完毕，返回</Button>}
    {hasSession && (!consent?.accepted || consent.requiresRenewal) ? <Button className='logout' onClick={logout}>不同意并退出登录</Button> : null}
  </View>;
}
