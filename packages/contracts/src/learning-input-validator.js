function isValidDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const [year, month, day] = value.split('-').map(Number);
  const date = new Date(Date.UTC(year, month - 1, day));
  return date.getUTCFullYear() === year && date.getUTCMonth() === month - 1 && date.getUTCDate() === day;
}

function validateRank(rank, totalStudents) {
  if (rank !== undefined && (!Number.isInteger(rank) || rank < 1)) return '排名必须是正整数';
  if (totalStudents !== undefined && (!Number.isInteger(totalStudents) || totalStudents < 1)) return '年级人数必须是正整数';
  if (rank !== undefined && totalStudents !== undefined && rank > totalStudents) return '排名不能大于年级人数';
  return undefined;
}

function validateSubjectNames(items) {
  if (items.length < 1) return '请至少填写一门科目';
  if (items.length > 12) return '科目数量不能超过12门';
  if (items.some((item) => !item.subject.trim() || item.subject.trim().length > 30)) return '科目名称必须为1–30个字符';
  const names = items.map((item) => item.subject.trim());
  if (new Set(names).size !== names.length) return '同一科目不能重复填写';
  return undefined;
}

export function validateExamInput(input) {
  const name = input.examName.trim();
  if (!name) return '请填写考试名称';
  if (name.length > 100) return '考试名称不能超过100个字符';
  if (!isValidDate(input.examDate)) return '请填写正确的考试日期';
  const subjectError = validateSubjectNames(input.subjects);
  if (subjectError) return subjectError === '请至少填写一门科目' ? '请至少填写一门学科成绩' : subjectError;
  if (input.subjects.some((item) => !Number.isFinite(item.score) || item.score < 0 || item.score > 300 || !Number.isFinite(item.fullScore) || item.fullScore <= 0 || item.fullScore > 300 || item.score > item.fullScore)) {
    return '单科成绩必须是0分到该科满分之间的数字';
  }
  if (!Number.isFinite(input.totalScore) || input.totalScore < 0 || input.totalScore > 1500) return '总分必须是0–1500之间的数字';
  return validateRank(input.rank, input.totalStudents);
}

export function validateGoalInput(input) {
  const title = input.title.trim();
  if (!title) return '请填写目标名称';
  if (title.length > 100) return '目标名称不能超过100个字符';
  if (input.targetUniversity !== undefined && input.targetUniversity.trim().length > 100) return '目标大学不能超过100个字符';
  if (input.targetMajor !== undefined && input.targetMajor.trim().length > 100) return '目标专业不能超过100个字符';
  if (input.targetTotalScore !== undefined && (!Number.isFinite(input.targetTotalScore) || input.targetTotalScore < 0 || input.targetTotalScore > 1500)) return '目标总分必须是0–1500之间的数字';
  if (input.targetRank !== undefined && (!Number.isInteger(input.targetRank) || input.targetRank < 1)) return '目标位次必须是正整数';
  if (input.targetDate !== undefined && !isValidDate(input.targetDate)) return '请填写正确的目标日期';
  const subjectError = validateSubjectNames(input.subjectTargets);
  if (subjectError) return subjectError === '请至少填写一门科目' ? '请至少设置一门学科目标分' : subjectError;
  if (input.subjectTargets.some((item) => !Number.isFinite(item.targetScore) || item.targetScore <= 0 || item.targetScore > 300 || !Number.isFinite(item.fullScore) || item.fullScore <= 0 || item.fullScore > 300 || item.targetScore > item.fullScore)) {
    return '单科目标分必须是大于0且不超过该科满分的数字';
  }
  return undefined;
}
