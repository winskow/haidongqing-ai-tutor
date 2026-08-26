# Seed 数据

V0.1 不内置虚构的 `auth.users`，避免 seed 在不同 Supabase 项目中因用户 ID 不一致而失败。

完成一次邮箱注册后，可在 SQL Editor 中使用对应用户 UUID 插入测试档案；应用的首次档案流程会自动完成同样的操作，因此通常不需要手工 seed。
