import { Button, Text, View } from '@tarojs/components';
import Taro, { useLoad } from '@tarojs/taro';
import { useState } from 'react';
import type { AccountOverview, ContentReport, ContentReportReason, IdentityProvider } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const providerLabel: Record<IdentityProvider, string> = {
  demo: '本地演示账号',
  supabase: 'APP 邮箱账号',
  wechat_miniprogram: '微信小程序',
};
const reportReasonLabel: Record<ContentReportReason, string> = { inaccurate: '内容不准确', harmful: '有害或不当', privacy: '涉及隐私', other: '其他问题' };
const reportStatusLabel: Record<ContentReport['status'], string> = { pending: '等待审核', reviewed: '审核中', resolved: '已处理' };

export default function AccountPage() {
  const [account, setAccount] = useState<AccountOverview | null>(null);
  const [reports, setReports] = useState<ContentReport[]>([]);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState('');

  useLoad(() => {
    const token = session.getToken();
    if (!token) return;
    void Promise.all([api.getAccount(token), api.listTutorReports(token)]).then(([nextAccount, nextReports]) => {
      setAccount(nextAccount); setReports(nextReports);
    }).catch((reason) => {
      setError(reason instanceof Error ? reason.message : '账号信息加载失败');
    });
  });

  const logout = async () => {
    const result = await Taro.showModal({ title: '退出登录', content: '退出后可以再次使用微信快捷登录。', confirmText: '退出' });
    if (!result.confirm) return;
    session.clear();
    await Taro.switchTab({ url: '/pages/home/index' });
  };

  const deleteAccount = async () => {
    const first = await Taro.showModal({
      title: '永久注销账号',
      content: '档案、考试、目标、任务、聊天、学习记忆、会员与双端关联都会永久删除，且无法恢复。',
      confirmText: '继续注销',
      confirmColor: '#B42318',
    });
    if (!first.confirm) return;
    const second = await Taro.showModal({
      title: '最后确认',
      content: '确定永久删除账号和全部个人学习数据吗？',
      confirmText: '永久删除',
      confirmColor: '#B42318',
    });
    if (!second.confirm) return;
    const token = session.getToken();
    if (!token) { setError('登录已失效，请重新登录'); return; }
    setLoading(true); setError('');
    try {
      await api.deleteAccount(token);
      session.clear();
      await Taro.showModal({ title: '账号已注销', content: '你的账号和个人学习数据已经删除。', showCancel: false });
      await Taro.switchTab({ url: '/pages/home/index' });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '账号注销失败，请稍后重试');
    } finally { setLoading(false); }
  };

  const exportData = async () => {
    const token = session.getToken();
    if (!token) { setError('登录已失效，请重新登录'); return; }
    setExporting(true); setError('');
    try {
      const data = await api.exportAccount(token);
      await Taro.setClipboardData({ data: JSON.stringify(data, null, 2) });
      await Taro.showToast({ title: '个人数据已复制', icon: 'success' });
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '个人数据导出失败，请稍后重试');
    } finally { setExporting(false); }
  };

  return <View className='page'>
    <Text className='eyebrow'>账号与隐私</Text>
    <Text className='title'>管理你的账号</Text>
    <Text className='copy'>查看已关联的登录方式，或者安全退出当前设备。</Text>

    <View className='card'>
      <Text className='cardTitle'>当前登录身份</Text>
      {(account?.identities || []).map((identity) => <View className='identity' key={`${identity.provider}-${identity.email || ''}`}>
        <Text className='dot'>●</Text>
        <View>
          <Text className='identityTitle'>{providerLabel[identity.provider]}</Text>
          {identity.email ? <Text className='muted'>{identity.email}</Text> : null}
        </View>
      </View>)}
      {!account && !error ? <Text className='muted'>正在读取账号信息…</Text> : null}
    </View>

    <View className='card'>
      <Text className='cardTitle'>今日 AI 用量</Text>
      <View className='usageMetrics'><View className='usageMetric'><Text className='usageValue'>{account?.entitlement.aiMessagesUsedToday ?? '—'}</Text><Text className='muted'>对话次数</Text></View><View className='usageMetric'><Text className='usageValue'>{account ? account.entitlement.aiInputTokensToday.toLocaleString() : '—'}</Text><Text className='muted'>输入 Token</Text></View><View className='usageMetric'><Text className='usageValue'>{account ? account.entitlement.aiOutputTokensToday.toLocaleString() : '—'}</Text><Text className='muted'>输出 Token</Text></View></View>
    </View>

    <View className='card'>
      <Text className='cardTitle'>我的 AI 内容反馈</Text>
      {reports.length === 0 ? <Text className='muted'>暂无举报记录，可在 Tutor 回答下方提交问题反馈。</Text> : reports.slice(0, 5).map((report) => <View className='reportItem' key={report.id}>
        <View className='reportHeader'><Text className='identityTitle'>{reportReasonLabel[report.reason]}</Text><Text className={`reportStatus ${report.status}`}>{reportStatusLabel[report.status]}</Text></View>
        <Text className='muted'>提交于 {new Date(report.createdAt).toLocaleString('zh-CN')}</Text>
        {report.resolutionMessage ? <Text className='reportResolution'>{report.resolutionMessage}</Text> : null}
      </View>)}
    </View>

    <Button className='secondary' onClick={logout}>退出当前账号</Button>
    <Button className='privacyButton' onClick={() => Taro.navigateTo({ url: '/pages/onboarding/index?mode=edit' })}>更正学习档案</Button>
    <Button className='privacyButton' loading={exporting} onClick={exportData}>复制个人数据副本</Button>
    <Button className='privacyButton' onClick={() => Taro.navigateTo({ url: '/pages/memory/index' })}>管理 AI 学习记忆</Button>
    <Button className='privacyButton' onClick={() => Taro.navigateTo({ url: '/pages/legal-consent/index' })}>查看协议与隐私设置</Button>
    <View className='dangerCard'>
      <Text className='dangerTitle'>注销账号</Text>
      <Text className='dangerCopy'>注销会立即删除全部个人学习数据，且无法恢复。</Text>
      <Button className='dangerButton' loading={loading} onClick={deleteAccount}>永久注销账号</Button>
    </View>
    {error ? <Text className='error'>{error}</Text> : null}
  </View>;
}
