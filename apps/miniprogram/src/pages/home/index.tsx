import { Button, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useCallback, useState } from 'react';
import type { AccountOverview, LearningDashboard, StudyTask } from '@haidongqing/contracts';
import { api, ApiError } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

export default function HomePage() {
  const [account, setAccount] = useState<AccountOverview | null>(null);
  const [dashboard, setDashboard] = useState<LearningDashboard | null>(null);
  const [loading, setLoading] = useState(false);
  const [updatingTaskId, setUpdatingTaskId] = useState('');
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const token = session.getToken();
    if (!token) return;
    setLoading(true); setError('');
    try {
      const [nextAccount, legalConsent] = await Promise.all([api.getAccount(token), api.getLegalConsent(token)]);
      if (!legalConsent.accepted || legalConsent.requiresRenewal) {
        await Taro.navigateTo({ url: '/pages/legal-consent/index' });
        return;
      }
      const [nextDashboard] = await Promise.all([api.getDashboard(token), api.getProfile(token)]);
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

  const login = async () => {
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

  const generatePlan = async () => {
    const token = session.getToken();
    if (!token) return;
    setLoading(true); setError('');
    try {
      const tasks = await api.generatePlan(token);
      await Taro.showToast({ title: `已生成${tasks.length}项任务`, icon: 'success' });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '学习计划生成失败');
    } finally { setLoading(false); }
  };

  const toggleTask = async (task: StudyTask) => {
    const token = session.getToken();
    if (!token || updatingTaskId) return;
    setUpdatingTaskId(task.id); setError('');
    try {
      const updated = await api.updateTask(token, task.id, { status: task.status === 'completed' ? 'pending' : 'completed' });
      setDashboard((current) => current ? {
        ...current,
        todayTasks: current.todayTasks.map((item) => item.id === updated.id ? updated : item),
        weeklyTasks: current.weeklyTasks.map((item) => item.id === updated.id ? updated : item),
      } : current);
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '任务状态更新失败');
    } finally { setUpdatingTaskId(''); }
  };

  if (!session.getToken()) {
    return <View className='page hero'>
      <Text className='eyebrow'>从目标大学倒推今天</Text>
      <Text className='title'>海冬青升学 AI</Text>
      <Text className='description'>考试、目标、今日任务和 AI Tutor 使用同一份学习档案。</Text>
      <Button className='primary' loading={loading} onClick={login}>微信快捷登录</Button>
      <Button className='linkButton' onClick={() => Taro.navigateTo({ url: '/pages/legal-consent/index' })}>用户协议与隐私政策</Button>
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
    <View className='quickActions'>
      <Button className='quickButton' onClick={() => Taro.navigateTo({ url: '/pages/exam/index' })}>录入考试成绩</Button>
      <Button className='quickButton' onClick={() => Taro.navigateTo({ url: '/pages/goal/index' })}>设置升学目标</Button>
    </View>
    <Button className='planButton' loading={loading} onClick={generatePlan}>生成或更新七天计划</Button>
    <Button className='reviewButton' onClick={() => Taro.navigateTo({ url: '/pages/review/index' })}>查看与生成每周复盘</Button>
    <Text className='sectionTitle'>今天的任务</Text>
    {(dashboard?.todayTasks || []).map((task) => <View className='card task' key={task.id}>
      <View className='taskInfo'><Text className='taskSubject'>{task.subject || '综合'}</Text><Text className='taskTitle'>{task.knowledgePoint || task.title}</Text><Text className='taskMeta'>{task.estimatedMinutes} 分钟{task.content ? ` · ${task.content}` : ''}</Text></View>
      <View className='taskActions'><Button className='taskButton edit' onClick={() => Taro.navigateTo({ url: `/pages/task/index?id=${encodeURIComponent(task.id)}` })}>编辑</Button><Button className={`taskButton ${task.status === 'completed' ? 'done' : ''}`} loading={updatingTaskId === task.id} onClick={() => toggleTask(task)}>{task.status === 'completed' ? '恢复' : '完成'}</Button></View>
    </View>)}
    {!loading && dashboard?.todayTasks.length === 0 ? <View className='card muted'>App 和小程序共用同一份数据。录入考试并设置目标后即可生成学习计划。</View> : null}
    <Button className='secondary' loading={loading} onClick={() => void load()}>刷新进度</Button>
    {!account?.identities.some((identity) => identity.provider === 'supabase' || identity.provider === 'demo') ? <Button className='linkButton' onClick={() => Taro.navigateTo({ url: '/pages/account-link/index' })}>关联已有 APP 账号</Button> : null}
    <Button className='linkButton' onClick={() => Taro.navigateTo({ url: '/pages/account/index' })}>账号与隐私</Button>
  </View>;
}
