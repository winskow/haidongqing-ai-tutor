import { Button, Input, ScrollView, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useState } from 'react';
import type { ContentReportReason, TutorAvailability, TutorConversation, TutorMessage } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

export default function TutorPage() {
  const [conversation, setConversation] = useState<TutorConversation | null>(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [availability, setAvailability] = useState<TutorAvailability | null>(null);

  useDidShow(() => {
    const token = session.getToken();
    if (!token) return;
    setError('');
    void api.getTutorStatus(token).then(async (status) => {
      setAvailability(status);
      if (status.available) setConversation(await api.getConversation(token));
    }).catch((reason) => setError(reason instanceof Error ? reason.message : '加载失败'));
  });

  const send = async () => {
    const text = input.trim(); const token = session.getToken();
    if (!text || !token || sending || !availability?.available) return;
    setSending(true); setError(''); setInput('');
    const optimistic: TutorMessage = { id: `local-${Date.now()}`, role: 'user', content: text, createdAt: new Date().toISOString(), aiGenerated: false };
    setConversation((current) => current ? { ...current, messages: [...current.messages, optimistic] } : current);
    try {
      const result = await api.chat(token, text, conversation?.id);
      setConversation((current) => current ? { ...current, id: result.conversationId, messages: [...current.messages, result.message] } : current);
    } catch (reason) { setError(reason instanceof Error ? reason.message : '发送失败'); }
    finally { setSending(false); }
  };

  const reportMessage = async (messageId: string) => {
    const token = session.getToken();
    if (!token) return;
    const labels = ['内容不准确', '有害或不当', '涉及隐私', '其他问题'];
    const reasons: ContentReportReason[] = ['inaccurate', 'harmful', 'privacy', 'other'];
    try {
      const selected = await Taro.showActionSheet({ itemList: labels });
      await api.reportTutorMessage(token, messageId, reasons[selected.tapIndex]);
      await Taro.showToast({ title: '已提交审核', icon: 'success' });
    } catch (reason) {
      const message = reason instanceof Error ? reason.message : '';
      if (message) setError(message);
    }
  };

  if (!session.getToken()) return <View className='empty'>请先在“学习”页完成微信登录。</View>;

  if (error && !availability) return <View className='empty'><Text>{error}</Text></View>;

  if (!availability) return <View className='empty'>正在检查 Tutor 状态…</View>;

  if (availability && !availability.available) return <View className='unavailable'>
    <Text className='unavailableTitle'>AI Tutor 暂不可用</Text>
    <Text className='unavailableReason'>{availability.reason || '请稍后再试，其他学习功能仍可正常使用。'}</Text>
    {availability.canRequestConsent ? <Button className='consentButton' onClick={() => Taro.navigateTo({ url: '/pages/legal-consent/index' })}>前往协议与隐私</Button> : null}
  </View>;

  return <View className='tutorPage'>
    <ScrollView className='messages' scrollY scrollIntoView={conversation?.messages.at(-1)?.id}>
      {(conversation?.messages || []).map((message) => <View id={message.id} key={message.id} className={`bubble ${message.role}`}>
        <Text>{message.content}</Text>
        {message.role === 'assistant' ? <View className='aiMeta'><Text>AI 生成内容 · 请核验</Text><Text className='report' onClick={() => void reportMessage(message.id)}>举报</Text></View> : null}
      </View>)}
      {error ? <Text className='error'>{error}</Text> : null}
    </ScrollView>
    <View className='composer'>
      <Input className='input' value={input} maxlength={1000} placeholder='问问今天该先学什么…' onInput={(event) => setInput(event.detail.value)} confirmType='send' onConfirm={send} />
      <Button className='send' loading={sending} onClick={send}>发送</Button>
    </View>
  </View>;
}
