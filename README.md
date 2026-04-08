# 个人博客系统

基于 Flask 开发的个人博客，支持文章管理、分类/标签、评论、点赞、搜索、分页等功能。

## 主要功能

- 用户注册、登录、登出（管理员具有后台管理权限）
- 文章发布、编辑、删除、列表、详情页、阅读次数统计
- 文章分类（管理员可增删改查）
- 文章标签（支持多个标签，自动创建，管理员可管理）
- 评论系统（登录用户可评论，支持匿名显示）
- 评论点赞（防止重复点赞）
- 全文搜索（按标题/内容）
- 分页浏览（每页5篇文章，保留筛选条件）
- 后台管理（分类管理、标签管理）

## 技术栈

- 后端：Flask、SQLite、Werkzeug（密码哈希）
- 前端：HTML、CSS、Bootstrap 5、Jinja2 模板
- 部署：PythonAnywhere

## 本地运行

1. 克隆仓库：
   ```bash
   git clone https://github.com/你的用户名/博客项目名.git
   cd 博客项目名
创建虚拟环境并安装依赖：

bash
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
初始化数据库（自动创建表）：

bash
python -c "from app import init_db; init_db()"
运行应用：

bash
python app.py
访问 http://127.0.0.1:5000。