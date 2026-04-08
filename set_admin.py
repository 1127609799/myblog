import sqlite3

DATABASE = 'blog.db'

def set_admin(username):
    conn = sqlite3.connect(DATABASE)
    c = conn.cursor()
    c.execute('UPDATE users SET is_admin = 1 WHERE username = ?', (username,))
    conn.commit()
    conn.close()
    print(f"用户 {username} 已成为管理员")

if __name__ == '__main__':
    username = input("请输入要设置为管理员的用户名: ")
    set_admin(username)