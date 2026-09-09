-- V0.44 可编辑知识点任务：保留结构化知识点，兼容既有任务记录。

alter table public.study_tasks
  add column if not exists knowledge_point text;

comment on column public.study_tasks.knowledge_point is
  '学生当前任务聚焦的知识点；系统建议可由学生按实际错题调整。';
