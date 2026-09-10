import { Button, Input, Text, Textarea, View } from '@tarojs/components';
import Taro, { useDidShow, useRouter } from '@tarojs/taro';
import { useCallback, useState } from 'react';
import type { StudyTask, StudyTaskUpdate, TaskStatus } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

export default function TaskPage() {
  const router = useRouter<{ id?: string }>();
  const taskId = router.params.id ? decodeURIComponent(router.params.id) : '';
  const [task, setTask] = useState<StudyTask | null>(null);
  const [knowledgePoint, setKnowledgePoint] = useState('');
  const [content, setContent] = useState('');
  const [estimatedMinutes, setEstimatedMinutes] = useState('');
  const [actualMinutes, setActualMinutes] = useState('');
  const [resultNote, setResultNote] = useState('');
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const token = session.getToken();
    if (!token || !taskId) { setError('任务地址或登录状态已失效'); return; }
    setLoading(true); setError('');
    try {
      const dashboard = await api.getDashboard(token);
      const nextTask = dashboard.weeklyTasks.find((item) => item.id === taskId)
        || dashboard.todayTasks.find((item) => item.id === taskId);
      if (!nextTask) { setError('任务不存在或已经被更新，请返回学习首页刷新'); return; }
      setTask(nextTask);
      setKnowledgePoint(nextTask.knowledgePoint || nextTask.title.replace(`${nextTask.subject || ''} · `, ''));
      setContent(nextTask.content || '');
      setEstimatedMinutes(nextTask.estimatedMinutes.toString());
      setActualMinutes((nextTask.actualMinutes ?? nextTask.estimatedMinutes).toString());
      setResultNote(nextTask.resultNote || '');
    } catch (reason) { setError(reason instanceof Error ? reason.message : '任务加载失败'); }
    finally { setLoading(false); }
  }, [taskId]);

  useDidShow(() => { void load(); });

  const save = async (status?: TaskStatus) => {
    const token = session.getToken();
    if (!token || !task || saving) return;
    const point = knowledgePoint.trim();
    const steps = content.trim();
    const estimate = Number(estimatedMinutes);
    const actual = Number(actualMinutes);
    const nextStatus = status || task.status;
    if (!point) { setError('请填写本次练习的知识点'); return; }
    if (!steps) { setError('请填写具体任务步骤'); return; }
    if (!Number.isInteger(estimate) || estimate < 1 || estimate > 1440) { setError('计划用时必须是1–1440分钟的整数'); return; }
    if (nextStatus === 'completed' && (!Number.isInteger(actual) || actual < 0 || actual > 1440)) { setError('实际用时必须是0–1440分钟的整数'); return; }
    const update: StudyTaskUpdate = {
      title: [task.subject, point].filter(Boolean).join(' · ').slice(0, 120),
      knowledgePoint: point, content: steps, estimatedMinutes: estimate, resultNote: resultNote.trim(),
      ...(status ? { status } : {}),
      ...(nextStatus === 'completed' ? { actualMinutes: actual } : {}),
    };
    setSaving(true); setError('');
    try {
      await api.updateTask(token, task.id, update);
      await Taro.showToast({ title: status === 'completed' ? '任务已完成' : status === 'pending' ? '任务已恢复' : '修改已保存', icon: 'success' });
      await Taro.navigateBack();
    } catch (reason) { setError(reason instanceof Error ? reason.message : '任务更新失败'); }
    finally { setSaving(false); }
  };

  if (loading && !task) return <View className='empty'>正在读取任务…</View>;
  if (!task) return <View className='empty'><Text>{error || '任务不存在'}</Text><Button className='secondary' onClick={() => Taro.navigateBack()}>返回学习首页</Button></View>;

  return <View className='page'>
    <Text className='eyebrow'>{task.subject || '综合任务'} · {task.scheduledDate}</Text>
    <Text className='title'>调整今日任务</Text>
    <Text className='copy'>系统给出的是学习建议，请根据当天错题、课堂进度和实际完成情况修改。</Text>
    <Field label='知识点' value={knowledgePoint} maxlength={120} placeholder='例如：函数单调性' onInput={setKnowledgePoint} />
    <Text className='label'>任务步骤</Text>
    <Textarea className='textarea content' value={content} maxlength={1000} placeholder='写明错题复盘、同类练习和待解决问题' onInput={(event) => setContent(event.detail.value)} />
    <View className='split'>
      <View className='half'><Field label='计划用时（分钟）' value={estimatedMinutes} type='number' onInput={setEstimatedMinutes} /></View>
      <View className='half'><Field label='实际用时（分钟）' value={actualMinutes} type='number' onInput={setActualMinutes} /></View>
    </View>
    <Text className='label'>完成结果（选填）</Text>
    <Textarea className='textarea result' value={resultNote} maxlength={1000} placeholder='例如：完成函数错题8道，仍有2道需要复盘' onInput={(event) => setResultNote(event.detail.value)} />
    {task.sourceReason ? <View className='reason'><Text className='reasonTitle'>安排原因</Text><Text>{task.sourceReason}</Text></View> : null}
    {error ? <Text className='error'>{error}</Text> : null}
    <Button className='primary' loading={saving} onClick={() => void save(task.status === 'completed' ? 'pending' : 'completed')}>{task.status === 'completed' ? '保存并恢复为待完成' : '保存并记录完成'}</Button>
    <Button className='secondary' loading={saving} onClick={() => void save()}>仅保存修改</Button>
  </View>;
}

function Field({ label, value, placeholder, type = 'text', maxlength, onInput }: { label: string; value: string; placeholder?: string; type?: 'text' | 'number'; maxlength?: number; onInput(value: string): void }) {
  return <View className='field'><Text className='label'>{label}</Text><Input className='input' type={type} value={value} maxlength={maxlength} placeholder={placeholder} onInput={(event) => onInput(event.detail.value)} /></View>;
}
