const separators = /[、,，/\s]+/;

export function parseSubjectCombination(value) {
  return Array.from(new Set(String(value || '').split(separators).map((subject) => subject.trim()).filter(Boolean)));
}

export function updateSubjectSelection(currentValue, subject, selectableSubjects, maximumSubjects = 3, selectionMode = 'three_plus_three') {
  if (!selectableSubjects.includes(subject)) return currentValue;

  const selected = parseSubjectCombination(currentValue).filter((value) => selectableSubjects.includes(value));
  if (selected.includes(subject)) return selected.filter((value) => value !== subject).join('、');

  const isTraditionalTrack = selectableSubjects.length === 2
    && selectableSubjects.includes('文科')
    && selectableSubjects.includes('理科');
  if (isTraditionalTrack) return subject;
  if (selectionMode === 'three_plus_one_plus_two') {
    const firstChoices = ['物理', '历史'];
    if (firstChoices.includes(subject)) {
      return [...selected.filter((value) => !firstChoices.includes(value)), subject]
        .sort((left, right) => selectableSubjects.indexOf(left) - selectableSubjects.indexOf(right))
        .join('、');
    }
    const selectedSecondChoices = selected.filter((value) => !firstChoices.includes(value));
    if (selectedSecondChoices.length >= 2 || selected.length >= maximumSubjects) return selected.join('、');
  }
  if (selected.length >= maximumSubjects) return selected.join('、');

  return [...selected, subject]
    .sort((left, right) => selectableSubjects.indexOf(left) - selectableSubjects.indexOf(right))
    .join('、');
}
