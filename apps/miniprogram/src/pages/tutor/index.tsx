import { Button, Input, ScrollView, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useState } from 'react';
import type { ContentReportReason, TutorAvailability, TutorConversation, TutorMessage } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

interface FailedMessage {
  content: string;
  localId: string;
}

export default function TutorPage() {
  const [conversation, setConversation] = useState<TutorConversation | null>(null);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [error, setError] = useState('');
  const [failedMessage, setFailedMessage] = useState<FailedMessage | null>(null);
  const [availability, setAvailability] = useState<TutorAvailability | null>(null);

  const load = async () => {
    const token = session.getToken();
    if (!token) return;
    setError('');
    try {
      const status = await api.getTutorStatus(token);
      setAvailability(status);
      if (status.available) setConversation(await api.getConversation(token));
      else setConversation(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '加载失败');
    }
  };

  useDidShow(() => {
    void load();
  });

  const send = async (value = input) => {
    const text = value.trim(); const token = session.getToken();
    if (!text || !token || sending || !availability?.available) return;
    const optimistic: TutorMessage = { id: `local-${Date.now()}`, role: 'user', content: text, createdAt: new Date().toISOString(), aiGenerated: false };
    const previousFailedId = failedMessage?.localId;
    setSending(true); setError(''); setInput(''); setFailedMessage(null);
    setConversation((current) => current ? { ...current, messages: [...current.messages.filter((message) => message.id !== previousFailedId), optimistic] } : current);
    try {
      const result = await api.chat(token, text, conversation?.id);
      setConversation((current) => current ? { ...current, id: result.conversationId, messages: [...current.messages, result.message] } : current);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : '发送失败');
      setFailedMessage({ content: text, localId: optimistic.id });
    }
    finally { setSending(false); }
  };

  const retry = () => {
    if (!failedMessage) return;
    void send(failedMessage.content);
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

  if (!availability) return <View className='empty'>{error ? <><Text>{error}</Text><Button className='reload' onClick={() => void load()}>重新加载</Button></> : <Text>正在检查 Tutor 状态…</Text>}</View>;

  if (availability && !availability.available) return <View className='unavailable'>
    <Text className='unavailableTitle'>AI Tutor 暂不可用</Text>
    <Text className='unavailableReason'>{availability.reason || '请稍后再试，其他学习功能仍可正常使用。'}</Text>
    {availability.canRequestConsent ? <Button className='consentButton' onClick={() => Taro.navigateTo({ url: '/pages/legal-consent/index' })}>前往协议与隐私</Button> : null}
  </View>;

  if (!conversation) return <View className='empty'>{error ? <><Text>{error}</Text><Button className='reload' onClick={() => void load()}>重新加载</Button></> : <Text>正在加载历史对话…</Text>}</View>;

  return <View className='tutorPage'>
    <ScrollView className='messages' scrollY scrollIntoView={conversation?.messages.at(-1)?.id}>
      {(conversation?.messages || []).map((message) => <View id={message.id} key={message.id} className={`bubble ${message.role}`}>
        <Text>{message.content}</Text>
        {message.role === 'assistant' ? <View className='aiMeta'><Text>AI 生成内容 · 请核验</Text><Text className='report' onClick={() => void reportMessage(message.id)}>举报</Text></View> : null}
      </View>)}
      {sending ? <Text className='thinking'>Tutor 正在思考…</Text> : failedMessage ? <View className='retryRow'><Button className='retryMessage' onClick={retry}>{error || '发送失败'} · 点击重试</Button></View> : error ? <Text className='error'>{error}</Text> : null}
    </ScrollView>
    <View className='composer'>
      <Input className='input' value={input} maxlength={1000} placeholder='问问今天该先学什么…' onInput={(event) => setInput(event.detail.value)} confirmType='send' onConfirm={() => void send()} />
      <Button className='send' loading={sending} disabled={!input.trim() || sending} onClick={() => void send()}>发送</Button>
    </View>
  </View>;
}
