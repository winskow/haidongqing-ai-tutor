import { Button, Input, Picker, Text, View } from '@tarojs/components';
import Taro from '@tarojs/taro';
import { useState } from 'react';
import type { Grade } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const grades: Grade[] = ['高一', '高二', '高三'];

export default function OnboardingPage() {
  const [nickname, setNickname] = useState('');
  const [grade, setGrade] = useState<Grade>('高一');
  const [minutes, setMinutes] = useState('90');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const save = async () => {
    const token = session.getToken();
    if (!token) { setError('登录已失效，请返回首页重新登录'); return; }
    if (!nickname.trim()) { setError('请填写希望 Tutor 如何称呼你'); return; }
    setSaving(true); setError('');
    try {
      await api.saveProfile(token, {
        nickname: nickname.trim(), grade,
        dailyStudyMinutes: Math.min(Math.max(Number(minutes) || 90, 15), 1440),
      });
      await Taro.switchTab({ url: '/pages/home/index' });
    } catch (reason) { setError(reason instanceof Error ? reason.message : '保存失败'); }
    finally { setSaving(false); }
  };

  return <View className='onboarding'>
    <Text className='eyebrow'>第一步</Text>
    <Text className='title'>建立你的学习档案</Text>
    <Text className='copy'>这些信息会同时服务于小程序、APP、每日任务和 AI Tutor。</Text>
    <View className='field'><Text className='label'>Tutor 怎么称呼你</Text><Input className='input' maxlength={20} value={nickname} placeholder='例如：小青' onInput={(event) => setNickname(event.detail.value)} /></View>
    <View className='field'><Text className='label'>当前年级</Text><Picker mode='selector' range={grades} value={grades.indexOf(grade)} onChange={(event) => setGrade(grades[Number(event.detail.value)] || '高一')}><View className='picker'>{grade}<Text>⌄</Text></View></Picker></View>
    <View className='field'><Text className='label'>每天可自主学习时间（分钟）</Text><Input className='input' type='number' value={minutes} onInput={(event) => setMinutes(event.detail.value)} /></View>
    {error ? <Text className='error'>{error}</Text> : null}
    <Button className='primary' loading={saving} onClick={save}>保存并开始学习</Button>
  </View>;
}
