import { Button, Input, Text, View } from '@tarojs/components';
import Taro from '@tarojs/taro';
import { useState } from 'react';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

export default function AccountLinkPage() {
  const [code, setCode] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const claim = async () => {
    const token = session.getToken();
    if (!token) { setError('登录已失效，请先重新登录'); return; }
    const normalized = code.trim().toUpperCase();
    if (normalized.replace(/-/g, '').length !== 10) { setError('请输入 APP 中显示的10位绑定码'); return; }
    setLoading(true); setError('');
    try {
      const auth = await api.claimAccountLinkCode(token, normalized);
      session.setToken(auth.accessToken);
      await Taro.showModal({ title: '关联成功', content: '考试、任务、聊天记录、学习记忆和会员权益已经合并。', showCancel: false });
      await Taro.switchTab({ url: '/pages/home/index' });
    } catch (reason) { setError(reason instanceof Error ? reason.message : '账号关联失败'); }
    finally { setLoading(false); }
  };

  return <View className='page'>
    <Text className='eyebrow'>双端数据同步</Text>
    <Text className='title'>输入 APP 绑定码</Text>
    <Text className='copy'>在海冬青 APP 首页点击头像，进入“账号与双端同步”，生成一个10分钟有效的一次性绑定码。</Text>
    <View className='notice'>
      <Text className='noticeTitle'>合并规则</Text>
      <Text className='noticeText'>保留 APP 的档案和目标；小程序中的考试、任务、聊天与学习记忆会合并过去；会员保留较高等级。</Text>
    </View>
    <Input className='input' value={code} maxlength={11} placeholder='例如 ABCDE-23456' onInput={(event) => setCode(event.detail.value.toUpperCase())} />
    {error ? <Text className='error'>{error}</Text> : null}
    <Button className='primary' loading={loading} onClick={claim}>确认关联并合并数据</Button>
  </View>;
}
