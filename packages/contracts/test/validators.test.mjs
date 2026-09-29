import test from 'node:test';
import assert from 'node:assert/strict';
import { validateStudentProfile } from '../src/student-profile-validator.js';
import { validateExamInput, validateGoalInput } from '../src/learning-input-validator.js';
import { parseSubjectCombination, updateSubjectSelection } from '../src/subject-selection.js';

const validProfile = { nickname: '小青', grade: '高二' };
const validExam = {
  examName: '九月月考',
  examDate: '2026-09-19',
  totalScore: 620,
  rank: 25,
  totalStudents: 600,
  subjects: [
    { subject: '数学', score: 128, fullScore: 150 },
    { subject: '英语', score: 120, fullScore: 150 },
  ],
};
const validGoal = {
  title: '冲刺目标大学',
  targetUniversity: '目标大学',
  targetTotalScore: 650,
  targetRank: 50,
  targetDate: '2027-06-01',
  subjectTargets: [
    { subject: '数学', targetScore: 135, fullScore: 150 },
    { subject: '英语', targetScore: 130, fullScore: 150 },
  ],
};

test('student profile accepts a valid minimal profile', () => {
  assert.equal(validateStudentProfile(validProfile), undefined);
});

test('student profile rejects blank and oversized text', () => {
  assert.equal(validateStudentProfile({ ...validProfile, nickname: ' ' }), '请填写姓名或昵称');
  assert.equal(validateStudentProfile({ ...validProfile, targetMajor: '专'.repeat(101) }), '目标专业不能超过100个字符');
});

test('student profile rejects invalid score, rank, and study duration', () => {
  assert.equal(validateStudentProfile({ ...validProfile, currentTotalScore: Number.NaN }), '当前总成绩必须是0–1000之间的数字');
  assert.equal(validateStudentProfile({ ...validProfile, rank: 10, totalStudents: 5 }), '年级排名不能大于年级人数');
  assert.equal(validateStudentProfile({ ...validProfile, dailyStudyMinutes: 1441 }), '每天学习时间必须是0–1440分钟的整数');
});

test('exam accepts valid input', () => {
  assert.equal(validateExamInput(validExam), undefined);
});

test('exam rejects impossible dates and totals outside server bounds', () => {
  assert.equal(validateExamInput({ ...validExam, examDate: '2026-02-29' }), '请填写正确的考试日期');
  assert.equal(validateExamInput({ ...validExam, totalScore: 1501 }), '总分必须是0–1500之间的数字');
});

test('exam rejects duplicate subjects and inconsistent ranks', () => {
  assert.equal(validateExamInput({ ...validExam, subjects: [validExam.subjects[0], validExam.subjects[0]] }), '同一科目不能重复填写');
  assert.equal(validateExamInput({ ...validExam, rank: 601 }), '排名不能大于年级人数');
});

test('exam rejects scores outside the subject full score', () => {
  assert.equal(validateExamInput({ ...validExam, subjects: [{ subject: '数学', score: 151, fullScore: 150 }] }), '单科成绩必须是0分到该科满分之间的数字');
});

test('goal accepts valid input', () => {
  assert.equal(validateGoalInput(validGoal), undefined);
});

test('goal rejects zero subject targets and fractional ranks', () => {
  assert.equal(validateGoalInput({ ...validGoal, subjectTargets: [{ subject: '数学', targetScore: 0, fullScore: 150 }] }), '单科目标分必须是大于0且不超过该科满分的数字');
  assert.equal(validateGoalInput({ ...validGoal, targetRank: 1.5 }), '目标位次必须是正整数');
});

test('goal rejects invalid dates and oversized destination text', () => {
  assert.equal(validateGoalInput({ ...validGoal, targetDate: '2027-04-31' }), '请填写正确的目标日期');
  assert.equal(validateGoalInput({ ...validGoal, targetUniversity: '校'.repeat(101) }), '目标大学不能超过100个字符');
});

test('subject selection parses common separators and removes duplicates', () => {
  assert.deepEqual(parseSubjectCombination('物理，化学/生物 物理'), ['物理', '化学', '生物']);
});

test('subject selection only accepts subjects allowed by the province', () => {
  const allowed = ['物理', '化学', '生物', '政治', '历史', '地理'];
  assert.equal(updateSubjectSelection('物理、化学', '技术', allowed), '物理、化学');
  assert.equal(updateSubjectSelection('物理、化学', '生物', allowed), '物理、化学、生物');
});

test('subject selection stops at three and supports toggling', () => {
  const allowed = ['物理', '化学', '生物', '政治'];
  assert.equal(updateSubjectSelection('物理、化学、生物', '政治', allowed), '物理、化学、生物');
  assert.equal(updateSubjectSelection('物理、化学、生物', '化学', allowed), '物理、生物');
});

test('traditional arts and science track is a single choice', () => {
  const allowed = ['文科', '理科'];
  assert.equal(updateSubjectSelection('文科', '理科', allowed), '理科');
});

test('three plus one plus two replaces the first-choice subject and limits second choices', () => {
  const allowed = ['物理', '历史', '化学', '生物', '政治', '地理'];
  assert.equal(updateSubjectSelection('物理、化学、生物', '历史', allowed, 3, 'three_plus_one_plus_two'), '历史、化学、生物');
  assert.equal(updateSubjectSelection('物理、化学、生物', '政治', allowed, 3, 'three_plus_one_plus_two'), '物理、化学、生物');
});
