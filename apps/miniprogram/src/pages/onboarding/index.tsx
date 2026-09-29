import { Button, Input, Picker, Text, View } from '@tarojs/components';
import Taro, { useLoad } from '@tarojs/taro';
import { useState } from 'react';
import { validateStudentProfile } from '@haidongqing/contracts/student-profile-validator';
import { parseSubjectCombination, updateSubjectSelection } from '@haidongqing/contracts/subject-selection';
import type { Grade, ProvincePolicy, StudentProfile } from '@haidongqing/contracts';
import { api } from '@/lib/api';
import { session } from '@/lib/session';
import './index.css';

const grades: Grade[] = ['高一', '高二', '高三'];
const shortProvinceName = (value: string) => value.replace(/(壮族自治区|回族自治区|维吾尔自治区|自治区|省|市)$/, '');

export default function OnboardingPage() {
  const [nickname, setNickname] = useState('');
  const [grade, setGrade] = useState<Grade>('高一');
  const [minutes, setMinutes] = useState('90');
  const [province, setProvince] = useState('');
  const [provincePolicies, setProvincePolicies] = useState<ProvincePolicy[]>([]);
  const [subjectCombination, setSubjectCombination] = useState('');
  const [currentTotalScore, setCurrentTotalScore] = useState('');
  const [rank, setRank] = useState('');
  const [totalStudents, setTotalStudents] = useState('');
  const [targetUniversity, setTargetUniversity] = useState('');
  const [targetMajor, setTargetMajor] = useState('');
  const [weakestSubject, setWeakestSubject] = useState('');
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useLoad((options) => {
    setEditing(options.mode === 'edit');
    const token = session.getToken();
    if (!token) return;
    void api.getAdmissionProvinces(token)
      .then(setProvincePolicies)
      .catch(() => undefined);
    void api.getProfile(token).then((profile) => {
      setNickname(profile.nickname);
      setGrade(profile.grade || '高一');
      setMinutes(String(profile.dailyStudyMinutes ?? 90));
      setProvince(profile.province || '');
      setSubjectCombination(profile.subjectCombination || '');
      setCurrentTotalScore(profile.currentTotalScore == null ? '' : String(profile.currentTotalScore));
      setRank(profile.rank == null ? '' : String(profile.rank));
      setTotalStudents(profile.totalStudents == null ? '' : String(profile.totalStudents));
      setTargetUniversity(profile.targetUniversity || '');
      setTargetMajor(profile.targetMajor || '');
      setWeakestSubject(profile.weakestSubject || '');
      setEditing(true);
    }).catch(() => undefined);
  });

  const optionalNumber = (value: string) => value.trim() ? Number(value) : undefined;
  const provinceOptions = provincePolicies.map((policy) => shortProvinceName(policy.name));
  const provinceChoices = ['暂不选择', ...Array.from(new Set([...(province ? [shortProvinceName(province)] : []), ...provinceOptions]))];
  const selectedPolicy = provincePolicies.find((policy) => shortProvinceName(policy.name) === shortProvinceName(province));
  const selectedSubjects = parseSubjectCombination(subjectCombination).filter((subject) => selectedPolicy?.selectableSubjects.includes(subject));

  const save = async () => {
    const token = session.getToken();
    if (!token) { setError('登录已失效，请返回首页重新登录'); return; }
    if (!nickname.trim()) { setError('请填写希望 Tutor 如何称呼你'); return; }
    const nextProfile: StudentProfile = {
      nickname: nickname.trim(), grade,
      province: province.trim() || undefined,
      subjectCombination: subjectCombination.trim() || undefined,
      currentTotalScore: optionalNumber(currentTotalScore), rank: optionalNumber(rank), totalStudents: optionalNumber(totalStudents),
      targetUniversity: targetUniversity.trim() || undefined, targetMajor: targetMajor.trim() || undefined,
      dailyStudyMinutes: optionalNumber(minutes), weakestSubject: weakestSubject.trim() || undefined,
    };
    const validationError = validateStudentProfile(nextProfile);
    if (validationError) { setError(validationError); return; }
    setSaving(true); setError('');
    try {
      await api.saveProfile(token, nextProfile);
      await Taro.switchTab({ url: '/pages/home/index' });
    } catch (reason) { setError(reason instanceof Error ? reason.message : '保存失败'); }
    finally { setSaving(false); }
  };

  return <View className='onboarding'>
    <Text className='eyebrow'>{editing ? '个人信息更正' : '第一步'}</Text>
    <Text className='title'>{editing ? '更新你的学习档案' : '建立你的学习档案'}</Text>
    <Text className='copy'>这些信息会同时服务于小程序、APP、每日任务和 AI Tutor，之后可以随时回来修改。</Text>
    <View className='field'><Text className='label'>Tutor 怎么称呼你</Text><Input className='input' maxlength={50} value={nickname} placeholder='例如：小青' onInput={(event) => setNickname(event.detail.value)} /></View>
    <View className='field'><Text className='label'>当前年级</Text><Picker mode='selector' range={grades} value={grades.indexOf(grade)} onChange={(event) => setGrade(grades[Number(event.detail.value)] || '高一')}><View className='picker'>{grade}<Text>⌄</Text></View></Picker></View>
    <View className='field'><Text className='label'>高考省份（选填）</Text>{provinceOptions.length ? <Picker mode='selector' range={provinceChoices} value={province ? Math.max(provinceChoices.indexOf(shortProvinceName(province)), 0) : 0} onChange={(event) => { const value = provinceChoices[Number(event.detail.value)] || '暂不选择'; const nextProvince = value === '暂不选择' ? '' : value; if (nextProvince !== shortProvinceName(province)) setSubjectCombination(''); setProvince(nextProvince); }}><View className='picker'>{province ? shortProvinceName(province) : '暂不选择'}<Text>⌄</Text></View></Picker> : <View className='picker muted'>省份列表正在加载，可先跳过</View>}</View>
    <View className='field'><Text className='label'>选科组合（选填）</Text>{selectedPolicy ? <><View className='subjectOptions'>{selectedPolicy.selectableSubjects.map((subject) => <View key={subject} className={`subjectChip ${selectedSubjects.includes(subject) ? 'subjectChipActive' : ''}`} onClick={() => setSubjectCombination(updateSubjectSelection(subjectCombination, subject, selectedPolicy.selectableSubjects, 3, selectedPolicy.subjectSelectionMode))}>{subject}</View>)}</View><Text className='subjectHint'>{selectedPolicy.subjectSelectionMode === 'arts_science' ? '请选择文科或理科，再次点击可取消。' : selectedPolicy.subjectSelectionMode === 'three_plus_one_plus_two' ? `物理/历史二选一，再选两门；已选${selectedSubjects.length}门。` : `最多选择3门，已选${selectedSubjects.length}门；再次点击可取消。`}</Text></> : <Text className='subjectHint'>请先选择高考省份，也可以暂时跳过。</Text>}</View>
    <View className='split'>
      <View className='half'><Text className='label'>当前总分</Text><Input className='input' type='digit' value={currentTotalScore} onInput={(event) => setCurrentTotalScore(event.detail.value)} /></View>
      <View className='half'><Text className='label'>年级排名</Text><Input className='input' type='number' value={rank} onInput={(event) => setRank(event.detail.value)} /></View>
    </View>
    <View className='field'><Text className='label'>年级总人数（选填）</Text><Input className='input' type='number' value={totalStudents} onInput={(event) => setTotalStudents(event.detail.value)} /></View>
    <View className='field'><Text className='label'>目标大学（选填）</Text><Input className='input' maxlength={100} value={targetUniversity} onInput={(event) => setTargetUniversity(event.detail.value)} /></View>
    <View className='field'><Text className='label'>目标专业（选填）</Text><Input className='input' maxlength={100} value={targetMajor} onInput={(event) => setTargetMajor(event.detail.value)} /></View>
    <View className='field'><Text className='label'>每天可自主学习时间（分钟）</Text><Input className='input' type='number' value={minutes} onInput={(event) => setMinutes(event.detail.value)} /></View>
    <View className='field'><Text className='label'>当前最薄弱科目（选填）</Text><Input className='input' maxlength={50} value={weakestSubject} onInput={(event) => setWeakestSubject(event.detail.value)} /></View>
    {error ? <Text className='error'>{error}</Text> : null}
    <Button className='primary' loading={saving} onClick={save}>{editing ? '保存更正' : '保存并开始学习'}</Button>
  </View>;
}
