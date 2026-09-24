import { Button, Checkbox, CheckboxGroup, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useCallback, useState } from 'react';
import type { AccountOverview, LearningDashboard } from '@haidongqing/contracts';
import { api, ApiError } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

export default function HomePage() {
  const [account, setAccount] = useState<AccountOverview | null>(null);
  const [dashboard, setDashboard] = useState<LearningDashboard | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const token = session.getToken();
    if (!token) return;
    setLoading(true); setError('');
    try {
      const [nextAccount, nextDashboard] = await Promise.all([api.getAccount(token), api.getDashboard(token), api.getProfile(token)]);
      setAccount(nextAccount); setDashboard(nextDashboard);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 401) session.clear();
      if (reason instanceof ApiError && reason.status === 404) {
        await Taro.navigateTo({ url: '/pages/onboarding/index' });
        return;
      }
      setError(reason instanceof Error ? reason.message : '加载失败');
    } finally { setLoading(false); }
  }, []);

  useDidShow(() => { void load(); });

  const openDocument = (document: 'privacy' | 'terms' | 'minors') => {
    void Taro.navigateTo({ url: `/pages/legal/index?document=${document}` });
  };

  const login = async () => {
    if (!accepted) {
      await Taro.showToast({ title: '请先阅读并同意协议', icon: 'none' });
      return;
    }
    setLoading(true); setError('');
    try {
      const result = await Taro.login();
      const auth = await api.wechatLogin(result.code);
      session.setToken(auth.accessToken);
      setAccount(auth.account);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '微信登录失败');
    } finally { setLoading(false); }
  };

  if (!session.getToken()) {
    return <View className='page hero'>
      <Text className='eyebrow'>从目标大学倒推今天</Text>
      <Text className='title'>海冬青升学 AI</Text>
      <Text className='description'>考试、目标、今日任务和 AI Tutor 使用同一份学习档案。</Text>
      <View className='minorNotice'>未成年人请在监护人知情和指导下使用。不要提交身份证号、家庭住址、联系方式或成绩单原图等敏感信息。</View>
      <CheckboxGroup className='consent' onChange={(event) => setAccepted(event.detail.value.includes('accepted'))}>
        <Checkbox value='accepted' checked={accepted} color='#176b4d' />
        <Text className='consentText'>我已阅读并同意</Text>
        <Text className='legalLink' onClick={() => openDocument('terms')}>《用户协议》</Text>
        <Text className='legalLink' onClick={() => openDocument('privacy')}>《隐私政策》</Text>
        <Text className='consentText'>和</Text>
        <Text className='legalLink' onClick={() => openDocument('minors')}>《未成年人保护提示》</Text>
      </CheckboxGroup>
      <Button className='primary' loading={loading} onClick={login}>微信快捷登录</Button>
      {error ? <Text className='error'>{error}</Text> : null}
    </View>;
  }

  return <View className='page'>
    <View className='header'>
      <View><Text className='eyebrow'>今日学习</Text><Text className='title small'>继续靠近目标</Text></View>
      <Text className='quota'>AI 剩余 {account?.entitlement.aiMessagesRemainingToday ?? '—'} 次</Text>
    </View>
    {error ? <View className='card error'>{error}</View> : null}
    <View className='metrics'>
      <View className='metric'><Text className='metricValue'>{dashboard?.goalAchievementIndex ?? 0}</Text><Text>目标指数</Text></View>
      <View className='metric'><Text className='metricValue'>{dashboard?.taskCompletionRate ?? 0}%</Text><Text>本周完成</Text></View>
    </View>
    <Text className='sectionTitle'>今天的任务</Text>
    {(dashboard?.todayTasks || []).map((task) => <View className='card task' key={task.id}>
      <View><Text className='taskSubject'>{task.subject || '综合'}</Text><Text className='taskTitle'>{task.title}</Text></View>
      <Text className='minutes'>{task.estimatedMinutes} 分钟</Text>
    </View>)}
    {!loading && dashboard?.todayTasks.length === 0 ? <View className='card muted'>App 和小程序共用同一份数据。录入考试并设置目标后即可生成学习计划。</View> : null}
    <Button className='secondary' loading={loading} onClick={() => void load()}>刷新进度</Button>
    {!account?.identities.some((identity) => identity.provider === 'supabase' || identity.provider === 'demo') ? <Button className='linkButton' onClick={() => Taro.navigateTo({ url: '/pages/account-link/index' })}>关联已有 APP 账号</Button> : null}
    <Button className='linkButton' onClick={() => Taro.navigateTo({ url: '/pages/settings/index' })}>账户、安全与隐私设置</Button>
  </View>;
}
