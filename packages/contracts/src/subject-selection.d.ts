export declare function parseSubjectCombination(value?: string): string[];

export declare function updateSubjectSelection(
  currentValue: string,
  subject: string,
  selectableSubjects: readonly string[],
  maximumSubjects?: number,
  selectionMode?: 'three_plus_three' | 'three_plus_one_plus_two' | 'arts_science',
): string;
