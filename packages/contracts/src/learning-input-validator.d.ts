export interface ExamSubjectInput {
  subject: string;
  score: number;
  fullScore: number;
}

export interface ExamValidationInput {
  examName: string;
  examDate: string;
  totalScore: number;
  rank?: number;
  totalStudents?: number;
  subjects: ExamSubjectInput[];
}

export interface GoalSubjectInput {
  subject: string;
  targetScore: number;
  fullScore: number;
}

export interface GoalValidationInput {
  title: string;
  targetUniversity?: string;
  targetMajor?: string;
  targetTotalScore?: number;
  targetRank?: number;
  targetDate?: string;
  subjectTargets: GoalSubjectInput[];
}

export declare function validateExamInput(input: ExamValidationInput): string | undefined;
export declare function validateGoalInput(input: GoalValidationInput): string | undefined;
