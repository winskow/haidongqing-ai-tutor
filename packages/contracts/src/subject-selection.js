const separators = /[、,，/\s]+/;

export function parseSubjectCombination(value) {
  return Array.from(new Set(String(value || '').split(separators).map((subject) => subject.trim()).filter(Boolean)));
}

export function updateSubjectSelection(currentValue, subject, selectableSubjects, maximumSubjects = 3) {
  if (!selectableSubjects.includes(subject)) return currentValue;

  const selected = parseSubjectCombination(currentValue).filter((value) => selectableSubjects.includes(value));
  if (selected.includes(subject)) return selected.filter((value) => value !== subject).join('、');

  const isTraditionalTrack = selectableSubjects.length === 2
    && selectableSubjects.includes('文科')
    && selectableSubjects.includes('理科');
  if (isTraditionalTrack) return subject;
  if (selected.length >= maximumSubjects) return selected.join('、');

  return [...selected, subject]
    .sort((left, right) => selectableSubjects.indexOf(left) - selectableSubjects.indexOf(right))
    .join('、');
}
