-- zxbl 数据库初始化
-- 安全约束：此脚本只新建 zxbl 库，绝不触碰其它库（如本机存在的 nvwaskills）

CREATE DATABASE IF NOT EXISTS zxbl
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

-- 建表由 SQLAlchemy 启动时自动完成（Base.metadata.create_all）。
-- 此脚本仅保证库存在和字符集正确。
