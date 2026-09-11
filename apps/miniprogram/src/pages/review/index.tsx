import { Button, Text, View } from '@tarojs/components';
import Taro, { useDidShow } from '@tarojs/taro';
import { useCallback, useState } from 'react';
import type { WeeklyReview } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const weekLabel = (weekStart: string) => {
  const start = new Date(`${weekStart}T00:00:00`);
  const end = new Date(start); end.setDate(end.getDate() + 6);
  return `${start.getMonth() + 1}月${start.getDate()}日—${end.getMonth() + 1}月${end.getDate()}日`;
};

export default function ReviewPage() {
  const [reviews, setReviews] = useState<WeeklyReview[]>([]);
  const [loading, setLoading] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async () => {
    const token = session.getToken();
    if (!token) { setError('请先登录后查看学习复盘'); return; }
    setLoading(true); setError('');
    try { setReviews(await api.listReviews(token)); }
    catch (reason) { setError(reason instanceof Error ? reason.message : '每周复盘加载失败'); }
    finally { setLoading(false); }
  }, []);

  useDidShow(() => { void load(); });

  const generate = async () => {
    const token = session.getToken();
    if (!token || generating) return;
    setGenerating(true); setError('');
    try {
      const review = await api.createReview(token);
      setReviews((current) => [review, ...current.filter((item) => item.weekStart !== review.weekStart)]
        .sort((left, right) => right.weekStart.localeCompare(left.weekStart)));
      await Taro.showToast({ title: '本周复盘已保存', icon: 'success' });
    } catch (reason) { setError(reason instanceof Error ? reason.message : '本周复盘生成失败'); }
    finally { setGenerating(false); }
  };

  if (!session.getToken()) return <View className='emptyPage'>请先在“学习”页完成微信登录。</View>;

  return <View className='page'>
    <View className='hero'>
      <Text className='eyebrow'>每周复盘</Text>
      <Text className='title'>看见持续进步</Text>
      <Text className='heroCopy'>复盘基于真实考试、任务完成情况和学习时长计算；目标指数反映学习进度，不代表录取概率。</Text>
    </View>
    <Button className='primary' loading={generating} onClick={() => void generate()}>生成或更新本周复盘</Button>
    {error ? <View className='errorCard'><Text>{error}</Text><Text className='retry' onClick={() => void load()}>重新加载</Text></View> : null}
    <View className='sectionHead'><Text className='sectionTitle'>最近复盘</Text><Text className='muted'>保留最近12周</Text></View>
    {loading && reviews.length === 0 ? <View className='emptyCard'>正在读取复盘记录…</View> : null}
    {!loading && reviews.length === 0 ? <View className='emptyCard'><Text className='emptyTitle'>还没有复盘记录</Text><Text className='muted center'>完成一些本周任务后，生成第一份学习复盘。</Text></View> : null}
    {reviews.map((review) => <View className='card' key={review.id}>
      <View className='reviewHead'><View><Text className='week'>{weekLabel(review.weekStart)}</Text><Text className='created'>更新于 {review.createdAt.slice(0, 10)}</Text></View><Text className='index'>{Math.round(review.goalAchievementIndex)}<Text className='indexUnit'> / 100</Text></Text></View>
      <View className='metrics'>
        <Metric label='任务完成' value={`${Math.round(review.taskCompletionRate)}%`} />
        <Metric label='成绩接近' value={`${Math.round(review.scoreCloseness)}%`} />
        <Metric label='学习连续' value={`${Math.round(review.continuity)}%`} />
        <Metric label='学习时长' value={`${review.studyMinutes}分`} />
      </View>
      <Text className='summary'>{review.summary}</Text>
    </View>)}
  </View>;
}

function Metric({ label, value }: { label: string; value: string }) {
  return <View className='metric'><Text className='metricValue'>{value}</Text><Text className='metricLabel'>{label}</Text></View>;
}
