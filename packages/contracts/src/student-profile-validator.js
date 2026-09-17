export function validateStudentProfile(profile) {
  const nickname = profile.nickname.trim();
  if (!nickname) return '请填写姓名或昵称';
  if (nickname.length > 50) return '姓名或昵称不能超过50个字符';

  const textLimits = [
    [profile.province, 50, '省份'],
    [profile.subjectCombination, 100, '选科组合'],
    [profile.targetUniversity, 100, '目标大学'],
    [profile.targetMajor, 100, '目标专业'],
    [profile.weakestSubject, 50, '薄弱科目'],
  ];
  const longField = textLimits.find(([value, limit]) => value !== undefined && value.trim().length > limit);
  if (longField) return `${longField[2]}不能超过${longField[1]}个字符`;

  if (profile.currentTotalScore !== undefined && (!Number.isFinite(profile.currentTotalScore) || profile.currentTotalScore < 0 || profile.currentTotalScore > 1000)) {
    return '当前总成绩必须是0–1000之间的数字';
  }
  if (profile.rank !== undefined && (!Number.isInteger(profile.rank) || profile.rank < 1)) return '年级排名必须是正整数';
  if (profile.totalStudents !== undefined && (!Number.isInteger(profile.totalStudents) || profile.totalStudents < 1)) return '年级人数必须是正整数';
  if (profile.rank !== undefined && profile.totalStudents !== undefined && profile.rank > profile.totalStudents) return '年级排名不能大于年级人数';
  if (profile.dailyStudyMinutes !== undefined && (!Number.isInteger(profile.dailyStudyMinutes) || profile.dailyStudyMinutes < 0 || profile.dailyStudyMinutes > 1440)) {
    return '每天学习时间必须是0–1440分钟的整数';
  }
  return undefined;
}
