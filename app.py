import sqlite3
from flask import Flask, render_template, request, redirect, url_for, session
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'some-important-word'  # 后续改为环境变量

DATABASE = 'blog.db'

def init_db():
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    # 创建用户表
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin INTEGER DEFAULT 0
        )
    ''')
    # 创建分类表
    c.execute('''
        CREATE TABLE IF NOT EXISTS categories(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    ''')
    # 创建文章表
    c.execute('''
        CREATE TABLE IF NOT EXISTS posts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER NOT NULL,
            category_id INTEGER,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (category_id) REFERENCES categories(id)
        )
    ''')
    # 创建标签表
    c.execute('''
        CREATE TABLE IF NOT EXISTS tags(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE NOT NULL
        )
    ''')
    # 创建文章-标签表
    c.execute('''
        CREATE TABLE IF NOT EXISTS post_tags(
            post_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (post_id, tag_id),
            FOREIGN KEY (post_id) REFERENCES posts(id),
            FOREIGN KEY (tag_id) REFERENCES tags(id)
        )
    ''')
    # 创建评论表
    c.execute('''
        CREATE TABLE IF NOT EXISTS comments(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id INTEGER,
            post_id INTEGER NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id),
            FOREIGN KEY (post_id) REFERENCES posts(id)
        )
    ''')
    # 创建点赞表
    c.execute('''
        CREATE TABLE IF NOT EXISTS comment_likes(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            comment_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (comment_id) REFERENCES comments(id),
            FOREIGN KEY (user_id) REFERENCES users(id),
            UNIQUE (comment_id, user_id)
        )
    ''')
    conn.commit()
    try:
        c.execute('ALTER TABLE posts ADD COLUMN views INTEGER DEFAULT 0')
    except sqlite3.OperationalError:
        # 列已存在，忽略异常
        pass
    conn.close()

init_db()

@app.route('/')
def index():
    search = request.args.get('q', '').strip()
    category_id = request.args.get('category')
    tag_id = request.args.get('tag')
    page = request.args.get('page', 1, type=int) # 当前页码，默认为1
    per_page = 5  # 默认显示5篇文章
    offset = (page - 1) * per_page
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()

    # 基础查询: 文章+作者名+分类名
    base_sql = '''
        SELECT posts.id, posts.title, posts.content, posts.created_at, users.username, categories.name
        FROM posts
        JOIN users ON posts.user_id = users.id
        LEFT JOIN categories ON posts.category_id = categories.id
    '''

    # ---------- 动态构建 WHERE 条件 ----------
    conditions = []
    params = []

    # 搜索条件
    if search:
        conditions.append('(posts.title LIKE ? OR posts.content LIKE ?)')
        like_pattern = f'%{search}%'
        params.append(like_pattern)
        params.append(like_pattern)

    # 分类条件
    if category_id:
        conditions.append('posts.category_id = ?')
        params.append(category_id)

    # 标签条件（需要额外 JOIN post_tags，且放在 WHERE 之前）
    need_tag_join = False
    if tag_id:
        need_tag_join = True
        conditions.append('post_tags.tag_id = ?')
        params.append(tag_id)

    # 构筑 WHERE 子句字符串
    where_clause = ''
    if conditions:
        where_clause = 'WHERE ' + ' AND '.join(conditions)

    # ---------- 查询当前页的文章 ----------
    if need_tag_join:
        # need_tag_join 为true 有标签的查询
        sql = base_sql + ' JOIN post_tags ON posts.id = post_tags.post_id ' + where_clause
        sql += ' ORDER BY posts.created_at DESC LIMIT ? OFFSET ?'
        c.execute(sql, params + [per_page, offset])
    else:
        # 无标签筛选
        sql  = base_sql + ' ' + where_clause
        sql += ' ORDER BY posts.created_at DESC LIMIT ? OFFSET ?'
        c.execute(sql, params + [per_page, offset])

    posts = c.fetchall()

    # ---------- 计算总文章数（用于分页） ----------
    # 构建计数 SQL
    if need_tag_join:
        count_sql = '''
            SELECT COUNT(DISTINCT posts.id)
            FROM posts
            JOIN post_tags ON posts.id = post_tags.post_id
        '''
    else:
        count_sql = 'SELECT COUNT(*) FROM posts'

    if where_clause:
        count_sql += ' ' + where_clause
    # 执行计数查询
    if params:
        c.execute(count_sql, params)
    else:
        c.execute(count_sql)
    total_count = c.fetchone()[0]
    total_pages = (total_count + per_page - 1) // per_page


    # ---------- 以下批量查询标签、评论数 ----------
    # 标签添加
    post_ids = [p[0] for p in posts]
    # 批量查询所有标签
    if post_ids:
        placeholders = ','.join('?' for _ in post_ids) # 生成一个字符串，有多少id就生成多少占位符？，方便后面查找
        c.execute(f'''
            SELECT pt.post_id, t.name
            FROM post_tags pt
            JOIN tags t ON pt.tag_id = t.id
            WHERE pt.post_id IN ({placeholders})
        ''', (post_ids))
        tag_rows = c.fetchall()
        tags_map = {}
        for post_id, tag_name in tag_rows:
            tags_map.setdefault(post_id, []).append(tag_name)
    else:
        tags_map = {}

    # 批量查询评论数
    if post_ids:
        placeholders = ','.join('?' for _ in post_ids)
        c.execute(f'''
            SELECT post_id, COUNT(*) as count
            FROM comments
            WHERE post_id in ({placeholders})
            GROUP BY post_id
        ''', post_ids)
        count_rows = c.fetchall()
        comment_count_map = {post_id: count for post_id, count in count_rows}
    else:
        comment_count_map = {}

    # 分类
    c.execute('SELECT id, name FROM categories ORDER BY name')  # 获取所有的分类
    all_categories = c.fetchall()

    # 标签
    c.execute('SELECT id, name FROM tags ORDER BY name')  # 获取所有的标签
    all_tags = c.fetchall()


    return render_template('index.html', posts=posts, categories=all_categories, tags_map=tags_map, all_tags=all_tags, comment_count_map=comment_count_map, page=page, total_pages=total_pages, category_id=category_id, tag_id=tag_id, search=search)


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        if not username or not password:
            return '密码不能为空'
        conn = sqlite3.connect(DATABASE)
        c = conn.cursor()
        c.execute('SELECT id FROM users WHERE username = ?', (username,))
        if c.fetchone():
            conn.close()
            return '用户名已存在'
        password_hash = generate_password_hash(password)
        c.execute('INSERT INTO users (username, password_hash) VALUES (?, ?)', (username, password_hash))
        conn.commit()
        conn.close()
        return redirect(url_for('login'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '').strip()
        if not username or not password:
            return '用户名和密码不能为空'
        conn = sqlite3.connect(DATABASE)
        c = conn.cursor()
        c.execute('SELECT id, password_hash, is_admin FROM users WHERE username = ?', (username,))
        user = c.fetchone()
        conn.close()
        if user and check_password_hash(user[1],password):
            session['user_id'] = user[0]
            session['username'] = username
            session['is_admin'] = user[2]
            return redirect(url_for('index'))
        else:
            return '用户名和密码错误'
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('login'))

@app.route('/post/new', methods=['GET', 'POST'])
def new_post():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        category_id = request.form.get('category_id', '').strip()
        tags_str = request.form.get('tags', '').strip()
        # 将中文逗号也替换为英文逗号
        tags_str = tags_str.replace('，', ',')
        if not title or not content:
            return '标题和内容不能为空'
        conn = sqlite3.connect(DATABASE)
        c = conn.cursor()
        c.execute('INSERT INTO posts (title, content, user_id, category_id) VALUES (?, ?, ?, ?)', (title, content, session['user_id'],category_id if category_id else None))
        post_id = c.lastrowid
        if tags_str:
            tag_names = [t.strip() for t in tags_str.split(',') if t.strip()]
            for name in tag_names:
                # 尝试插入标签
                c.execute('INSERT OR IGNORE INTO tags (name) VALUES (?)', (name,))
                # 获取标签id
                c.execute('SELECT id FROM tags WHERE name = ?', (name,))
                tag_id = c.fetchone()[0]
                # 插入关联
                c.execute('INSERT OR IGNORE INTO post_tags(post_id, tag_id) VALUES (?, ?)', (post_id, tag_id))
        conn.commit()
        conn.close()
        return redirect(url_for('index'))
    else:
        conn = sqlite3.connect(DATABASE)
        c = conn.cursor()
        c.execute('SELECT id, name FROM categories ORDER BY name')
        categories = c.fetchall()
        conn.close()
        return render_template('new_post.html', categories=categories)

@app.route('/delete/<int:post_id>')
def delete_post(post_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))

    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('DELETE FROM posts WHERE id = ? AND user_id = ?', (post_id, session['user_id']))
    conn.commit()
    conn.close()
    return redirect(url_for('index'))


@app.route('/edit/<int:post_id>', methods=['GET', 'POST'])
def edit_post(post_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()

    if request.method == 'POST':
        title = request.form.get('title', '').strip()
        content = request.form.get('content', '').strip()
        category_id = request.form.get('category_id')
        tags_str = request.form.get('tags', '').strip()
        # 将中文逗号替换为英文逗号
        tags_str = tags_str.replace('，', ',')
        if not title or not content:
            return '标题和内容不能为空'
        # 更新文章基本信息
        c.execute('''
            UPDATE posts
            SET title = ?, content = ?, category_id = ?, updated_at = CURRENT_TIMESTAMP
            WHERE id = ? AND user_id = ?
        ''', (title, content, category_id if category_id else None, post_id, session['user_id']))
        # 先删除旧的标签关联
        c.execute('DELETE FROM post_tags WHERE post_id = ?', (post_id,))

        # 处理新的标签
        if tags_str:
            tags_name = [t.strip() for t in tags_str.split(',') if t.strip()]
            for name in tags_name:
                c.execute('INSERT OR IGNORE INTO tags (name) VALUES (?)',(name,))
                c.execute('SELECT id FROM tags WHERE name = ?', (name,))
                tag_id = c.fetchone()[0]
                c.execute('INSERT OR IGNORE INTO post_tags (post_id, tag_id) VALUES (?, ?)', (post_id, tag_id))
        conn.commit()
        conn.close()
        return redirect(url_for('post_detail', post_id=post_id))
    else:
        c.execute('SELECT id, title, content, category_id FROM posts WHERE id = ? AND user_id = ?', (post_id, session['user_id']))
        post = c.fetchone()
        c.execute('SELECT id, name FROM categories ORDER BY name')
        categories = c.fetchall()
        if not post:
            return '文章不存在', 403
        c.execute('''
            SELECT t.name FROM tags t
            JOIN post_tags pt ON t.id = pt.tag_id
            WHERE pt.post_id = ?
        ''', (post_id,))
        tags = c.fetchall()
        tag_names = [t[0] for t in tags]
        tags_str = ','.join(tag_names)
        return render_template('edit.html', post=post, categories=categories, tags_str=tags_str)


@app.route('/post/<int:post_id>') # 文章详情
def post_detail(post_id):
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('UPDATE posts SET views = views + 1 WHERE id = ?', (post_id,))
    conn.commit()
    # 文章详情页
    c.execute('''
        SELECT posts.id, posts.title, posts.content, posts.created_at, users.id, users.username, categories.name, posts.views
        FROM posts 
        JOIN users ON posts.user_id = users.id
        LEFT JOIN categories ON posts.category_id = categories.id
        WHERE posts.id = ?
    ''', (post_id,))
    post = c.fetchone()
    # 文章标签
    c. execute('''
        SELECT t.name FROM tags t 
        JOIN post_tags pt ON t.id = pt.tag_id
        WHERE pt.post_id = ?
    ''', (post_id,))
    tags = c.fetchall()
    tag_names = [t[0] for t in tags]
    # 评论
    c.execute('''
        SELECT comments.id, comments.content, comments.created_at, users.username
        FROM comments
        LEFT JOIN users ON comments.user_id = users.id
        WHERE comments.post_id = ?
        ORDER BY comments.created_at DESC
    ''', (post_id,))
    comments = c.fetchall()
    # 点赞
    comment_ids = [row[0] for row in comments]
    if comment_ids:
        placeholders = ','.join('?' for _ in comment_ids)
        c.execute(f'''
            SELECT comment_id, COUNT(*) as likes
            FROM comment_likes
            WHERE comment_id IN ({placeholders})
            GROUP BY comment_id
        ''', comment_ids)
        like_counts = c.fetchall()
        like_dict = {}
        for comment_id, count in like_counts:
            like_dict[comment_id] = count
    else:
         like_dict = {}
    conn.close()
    if post is None:
        return '文章不存在', 404
    return render_template('post_detail.html', post=post, tag_names=tag_names, comments=comments, like_dict=like_dict)

@app.route('/post/<int:post_id>/comment', methods=['POST'])
def add_comment(post_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    content = request.form.get('content', '').strip()
    if not content:
        return redirect(url_for('post_detail', post_id=post_id))
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('''
        INSERT INTO comments (content, user_id, post_id)
        VALUES (?, ?, ?)
    ''', (content, session['user_id'], post_id))
    conn.commit()
    conn.close()
    return redirect(url_for('post_detail', post_id=post_id))

@app.route('/like/<int:comment_id>', methods=['POST'])
def like_comment(comment_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    user_id = session['user_id']
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('INSERT OR IGNORE INTO comment_likes (comment_id, user_id) VALUES (?, ?)', (comment_id, user_id))
    conn.commit()
    conn.close()

    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('SELECT post_id FROM comments WHERE id = ?', (comment_id,))
    post_id = c.fetchone()[0]
    conn.close()
    return redirect(url_for('post_detail', post_id=post_id))

@app.route('/admin/categories') # 管理员权限下分类管理
def admin_categories():
    if not session.get('is_admin'):
        return '无权限', 403
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('SELECT id, name FROM categories ORDER BY id')
    categories = c.fetchall()
    conn.close()
    return render_template('admin/categories.html', categories=categories)

@app.route('/admin/tags') # 管理员权限下标签管理页面
def admin_tags():
    if not session.get('is_admin'):
        return  '无权限', 403
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('SELECT id, name FROM tags ORDER BY name')
    tags = c.fetchall()
    conn.close()
    return render_template('admin/tags.html', tags=tags)

@app.route('/admin/tag/<int:tag_id>/edit', methods=['GET', 'POST'])  # 编辑标签
def edit_tag(tag_id):
    if not session.get('is_admin'):
        return '无权限', 403
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    if request.method == 'POST':
        new_name = request.form.get('name', '').strip()
        if not new_name:
            conn.close()
            return '标签不能为空'
        # 检查是否重复
        c.execute('SELECT id, name FROM tags WHERE name = ? AND id = ?', (new_name, tag_id))
        if c.fetchone():
            conn.close()
            return '标签名已存在'
        c.execute('UPDATE tags SET name = ? WHERE id = ?', (new_name, tag_id))
        conn.commit()
        conn.close()
        return redirect(url_for('admin_tags'))
    else:
        c.execute('SELECT id, name FROM tags WHERE id = ?', (tag_id,))
        tag = c.fetchone()
        conn.close()
        if not tag:
            return '标签不存在', 404
        return render_template('admin/edit_tag.html', tag=tag)

@app.route('/admin/tag/<int:tag_id>/delete', methods=['POST'])
def delete_tag(tag_id):
    if not session.get('is_admin'):
        return '无权限', 403
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    # 先删除所有文章关联该标签的记录 中间表
    c.execute('DELETE FROM post_tags WHERE tag_id = ?', (tag_id,))
    # 删除标签
    c.execute('DELETE FROM tags WHERE id = ?', (tag_id,))
    conn.commit()
    conn.close()
    return redirect(url_for('admin_tags'))

@app.route('/delete_comment/<int:comment_id>', methods=['POST'])
def delete_comment(comment_id):
    if not session.get('is_admin'):
        return '无权限', 403
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('SELECT post_id FROM comments WHERE id = ?', (comment_id,))
    row = c.fetchone()
    if row:
        post_id = row[0]
        c.execute('DELETE FROM comment_likes WHERE comment_id = ?', (comment_id,))
        c.execute('DELETE FROM comments WHERE id = ?', (comment_id,))
        conn.commit()
    conn.close()
    return redirect(url_for('post_detail',post_id=post_id))


@app.route('/admin/category/add', methods=['POST']) # 管理员权限下添加分类
def add_category():
    if not session.get('is_admin'):
        return '无权限', 403
    name  = request.form.get('name', '').strip()
    if name:
        conn = sqlite3.connect(DATABASE)
        c = conn.cursor()
        c.execute('INSERT INTO categories (name) VALUES (?)', (name,))
        conn.commit()
        conn.close()
    return redirect(url_for('admin_categories'))

if __name__ == '__main__':
    app.run(debug=True)