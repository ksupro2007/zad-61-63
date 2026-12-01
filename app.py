import os
import hashlib
from functools import wraps
from dotenv import load_dotenv
load_dotenv()

from flask import (Flask, render_template, request, send_from_directory,
                   session, redirect, url_for)
import pyodbc
from werkzeug.middleware.proxy_fix import ProxyFix

app = Flask(__name__)
app.secret_key = 'squishop-secret-key-change-in-production'
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)


# ========== БАЗА ДАННЫХ ==========
def get_db():
    try:
        server = os.environ.get('DB_SERVER', r'localhost\SQLEXPRESS')
        database = os.environ.get('DB_NAME', 'Scuishop')
        user = os.environ.get('DB_USER', '')
        password = os.environ.get('DB_PASSWORD', '')

        if user and password:
            conn_str = (
                "DRIVER={ODBC Driver 18 for SQL Server};"
                f"SERVER={server};"
                f"DATABASE={database};"
                f"UID={user};"
                f"PWD={password};"
                "Encrypt=no;"
                "TrustServerCertificate=yes;"
            )
        else:
            conn_str = (
                "DRIVER={ODBC Driver 18 for SQL Server};"
                f"SERVER={server};"
                f"DATABASE={database};"
                "Trusted_Connection=yes;"
                "Encrypt=no;"
                "TrustServerCertificate=yes;"
            )
        return pyodbc.connect(conn_str)
    except Exception as e:
        print(f"ОШИБКА БД: {e}")
        return None


def row_to_dict(cursor, row):
    cols = [c[0] for c in cursor.description]
    return dict(zip(cols, row))


# ========== ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ==========
def hash_password(password):
    return hashlib.sha256(password.encode('utf-8')).hexdigest()


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if not session.get('user'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated


# ========== CONTEXT PROCESSOR ==========
@app.context_processor
def inject_globals():
    try:
        cart = session.get('cart') or {}
        cart_count = sum(int(v) for v in cart.values())
    except Exception:
        cart_count = 0

    favorites_ids = set()
    user = session.get('user')
    if user and user.get('id'):
        try:
            conn = get_db()
            if conn:
                cursor = conn.cursor()
                cursor.execute(
                    "SELECT product_id FROM Favorites WHERE user_id = ?",
                    (int(user['id']),)
                )
                favorites_ids = {int(r[0]) for r in cursor.fetchall()}
                conn.close()
        except Exception as e:
            print(f"Ошибка загрузки избранного: {e}")
            favorites_ids = set()

    return {'cart_count': cart_count, 'favorites_ids': favorites_ids}


# ========== ПУБЛИЧНЫЕ СТРАНИЦЫ ==========
@app.route('/')
def index():
    conn = get_db()
    if not conn:
        return "<h1>Ошибка подключения к БД</h1>", 500
    cursor = conn.cursor()
    cursor.execute("SELECT TOP 6 * FROM Products")
    products = cursor.fetchall()
    conn.close()
    return render_template('index.html', products=products)


@app.route('/catalog')
def catalog():
    q = request.args.get('q', '').strip()
    cat = request.args.get('category', '').strip()
    sort = request.args.get('sort', 'default')

    conn = get_db()
    if not conn:
        return "Ошибка БД", 500
    cursor = conn.cursor()

    sql = "SELECT * FROM Products WHERE 1=1"
    params = []
    if q:
        sql += " AND name LIKE ?"
        params.append(f"%{q}%")
    if cat:
        sql += " AND category = ?"
        params.append(cat)
    if sort == 'price_asc':
        sql += " ORDER BY price ASC"
    elif sort == 'price_desc':
        sql += " ORDER BY price DESC"
    else:
        sql += " ORDER BY id"

    cursor.execute(sql, params)
    products = cursor.fetchall()

    cursor.execute("SELECT DISTINCT category FROM Products WHERE category IS NOT NULL")
    categories = [r[0] for r in cursor.fetchall()]
    conn.close()

    return render_template('catalog.html', products=products,
                           categories=categories, q=q, cat=cat, sort=sort)


@app.route('/about')
def about():
    return render_template('about.html')


@app.route('/product/<int:product_id>')
def product(product_id):
    conn = get_db()
    if not conn:
        return "Ошибка БД", 500
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Products WHERE id = ?", (product_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return "Товар не найден", 404
    prod = row_to_dict(cursor, row)

    cursor.execute("SELECT TOP 3 * FROM Products WHERE id <> ? ORDER BY NEWID()", (product_id,))
    similar = cursor.fetchall()

    cursor.execute("""
        SELECT r.id, r.rating, r.review_text, r.created_at, r.is_verified,
               r.photo_url, r.video_url,
               u.name AS author_name
        FROM Reviews r
        LEFT JOIN Users u ON r.user_id = u.id
        WHERE r.product_id = ?
        ORDER BY r.created_at DESC
    """, (product_id,))
    reviews = [row_to_dict(cursor, r) for r in cursor.fetchall()]

    conn.close()
    return render_template('product.html', product=prod, similar=similar, reviews=reviews)


@app.route('/images/<path:filename>')
def serve_image(filename):
    """Отдаёт картинки из папки static/images/"""
    import os
    from werkzeug.utils import safe_join
    
    directory = os.path.join(app.static_folder, 'images')
    filepath = safe_join(directory, filename)
    
    if filepath and os.path.isfile(filepath):
        return send_from_directory(directory, filename)
    
    # Для отладки — покажем, что ищем
    return f"Файл не найден. Ищем: {filepath}", 404


# ========== СЛУЖЕБНЫЕ ФАЙЛЫ ==========
@app.route('/robots.txt')
def robots():
    text = ("User-agent: *\n"
            "Allow: /\n"
            "Disallow: /cart\n"
            "Disallow: /checkout\n"
            "Disallow: /account\n"
            "Disallow: /settings\n"
            "Disallow: /orders\n"
            "Disallow: /favorites\n"
            "Disallow: /login\n"
            "Disallow: /register\n"
            "Sitemap: http://127.0.0.1:5000/sitemap.xml")
    return text, 200, {'Content-Type': 'text/plain'}


@app.route('/sitemap.xml')
def sitemap():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>http://127.0.0.1:5000/</loc></url>
  <url><loc>http://127.0.0.1:5000/catalog</loc></url>
  <url><loc>http://127.0.0.1:5000/about</loc></url>
  <url><loc>http://127.0.0.1:5000/product/1</loc></url>
</urlset>"""
    return xml, 200, {'Content-Type': 'application/xml'}


# ========== АВТОРИЗАЦИЯ ==========
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        conn = get_db()
        if conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM Users WHERE email = ?", (email,))
            row = cursor.fetchone()
            conn.close()
            if row:
                user = row_to_dict(cursor, row)
                if user['password_hash'] == hash_password(password):
                    session['user'] = {'id': user['id'], 'email': user['email'],
                                       'name': user.get('name')}
                    return redirect(url_for('account'))
        return render_template('login.html', error='Неверный email или пароль')
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        name = request.form.get('name', '').strip()
        conn = get_db()
        if conn:
            cursor = conn.cursor()
            try:
                cursor.execute(
                    "INSERT INTO Users (email, password_hash, name, bonus_points) VALUES (?, ?, ?, 100)",
                    (email, hash_password(password), name)
                )
                conn.commit()
                cursor.execute("SELECT * FROM Users WHERE email = ?", (email,))
                row = cursor.fetchone()
                conn.close()
                user = row_to_dict(cursor, row)
                session['user'] = {'id': user['id'], 'email': user['email'], 'name': name}
                return redirect(url_for('account'))
            except Exception as e:
                conn.close()
                return render_template('register.html', error=f'Ошибка: {e}')
    return render_template('register.html')


@app.route('/logout')
def logout():
    session.pop('user', None)
    return redirect(url_for('index'))


# ========== ЛИЧНЫЙ КАБИНЕТ ==========
@app.route('/account')
@login_required
def account():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Users WHERE id = ?", (session['user']['id'],))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return redirect(url_for('logout'))
    user = row_to_dict(cursor, row)

    cursor.execute("SELECT * FROM Orders WHERE user_id = ? ORDER BY created_at DESC", (user['id'],))
    orders = cursor.fetchall()
    conn.close()
    return render_template('account.html', user=user, orders=orders)


@app.route('/settings', methods=['GET', 'POST'])
@login_required
def settings():
    conn = get_db()
    cursor = conn.cursor()
    if request.method == 'POST':
        cursor.execute(
            "UPDATE Users SET name=?, surname=?, phone=?, address=? WHERE id=?",
            (request.form.get('name'), request.form.get('surname'),
             request.form.get('phone'), request.form.get('address'),
             session['user']['id'])
        )
        conn.commit()
    cursor.execute("SELECT * FROM Users WHERE id = ?", (session['user']['id'],))
    row = cursor.fetchone()
    user = row_to_dict(cursor, row)
    conn.close()
    msg = request.args.get('msg')
    return render_template('settings.html', user=user, msg=msg)


@app.route('/change_password', methods=['POST'])
@login_required
def change_password():
    old_pw = request.form.get('old_password', '')
    new_pw = request.form.get('new_password', '')
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT password_hash FROM Users WHERE id = ?", (session['user']['id'],))
    row = cursor.fetchone()
    if row and row[0] == hash_password(old_pw) and len(new_pw) >= 4:
        cursor.execute(
            "UPDATE Users SET password_hash = ? WHERE id = ?",
            (hash_password(new_pw), session['user']['id'])
        )
        conn.commit()
        msg = 'Пароль успешно изменён'
    else:
        msg = 'Ошибка: неверный старый пароль или новый слишком короткий (мин. 4 символа)'
    conn.close()
    return redirect(url_for('settings', msg=msg))


@app.route('/orders')
@login_required
def orders():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Users WHERE id = ?", (session['user']['id'],))
    row = cursor.fetchone()
    user = row_to_dict(cursor, row) if row else {'name': session['user'].get('name'), 'bonus_points': 0}

    cursor.execute("SELECT * FROM Orders WHERE user_id = ? ORDER BY created_at DESC",
                   (session['user']['id'],))
    order_list = cursor.fetchall()
    conn.close()
    return render_template('account.html', user=user, orders=order_list)


# ========== ИЗБРАННОЕ ==========
@app.route('/favorites')
@login_required
def favorites():
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("""
        SELECT p.* FROM Products p
        INNER JOIN Favorites f ON p.id = f.product_id
        WHERE f.user_id = ?
    """, (session['user']['id'],))
    products = cursor.fetchall()
    conn.close()
    return render_template('favorites.html', products=products)


@app.route('/toggle_favorite/<int:product_id>', methods=['POST'])
@login_required
def toggle_favorite(product_id):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT 1 FROM Favorites WHERE user_id = ? AND product_id = ?",
        (session['user']['id'], product_id)
    )
    if cursor.fetchone():
        cursor.execute(
            "DELETE FROM Favorites WHERE user_id = ? AND product_id = ?",
            (session['user']['id'], product_id)
        )
    else:
        cursor.execute(
            "INSERT INTO Favorites (user_id, product_id) VALUES (?, ?)",
            (session['user']['id'], product_id)
        )
    conn.commit()
    conn.close()
    return redirect(request.referrer or url_for('index'))


# ========== КОРЗИНА ==========
@app.route('/cart')
def cart():
    cart_items = session.get('cart', {})
    items = []
    total = 0
    if cart_items:
        conn = get_db()
        if conn:
            cursor = conn.cursor()
            for product_id, qty in cart_items.items():
                cursor.execute("SELECT * FROM Products WHERE id = ?", (int(product_id),))
                row = cursor.fetchone()
                if row:
                    prod = row_to_dict(cursor, row)
                    item_total = float(prod['price']) * qty
                    total += item_total
                    items.append({'product': prod, 'quantity': qty, 'item_total': item_total})
            conn.close()
    return render_template('cart.html', items=items, total=total)


@app.route('/add_to_cart/<int:product_id>', methods=['POST'])
def add_to_cart(product_id):
    qty = request.form.get('quantity', '1')
    try:
        qty = max(1, int(qty))
    except (ValueError, TypeError):
        qty = 1

    cart = session.get('cart', {})
    cart[str(product_id)] = cart.get(str(product_id), 0) + qty
    session['cart'] = cart
    session.modified = True
    session['flash'] = f'Добавлено в корзину: {qty} шт. 🛒'
    return redirect(request.referrer or url_for('index'))


@app.route('/update_cart/<int:product_id>', methods=['POST'])
def update_cart(product_id):
    action = request.form.get('action')
    cart = session.get('cart', {})
    key = str(product_id)

    if key not in cart:
        return redirect(url_for('cart'))

    if action == 'increase':
        cart[key] = cart[key] + 1
    elif action == 'decrease':
        cart[key] = cart[key] - 1
        if cart[key] <= 0:
            del cart[key]

    session['cart'] = cart
    session.modified = True
    return redirect(url_for('cart'))


@app.route('/remove_from_cart/<int:product_id>', methods=['POST'])
def remove_from_cart(product_id):
    cart = session.get('cart', {})
    if str(product_id) in cart:
        del cart[str(product_id)]
        session['cart'] = cart
        session.modified = True
    return redirect(url_for('cart'))


@app.route('/clear_cart', methods=['POST'])
def clear_cart():
    session.pop('cart', None)
    return redirect(url_for('cart'))


# ========== ОФОРМЛЕНИЕ ЗАКАЗА ==========
@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    if not session.get('cart'):
        return redirect(url_for('cart'))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        phone = request.form.get('phone', '').strip()
        address = request.form.get('address', '').strip()
        use_bonus = request.form.get('use_bonus') == 'on'

        cart_items = session.get('cart', {})
        conn = get_db()
        if not conn:
            return "Ошибка БД", 500
        cursor = conn.cursor()

        total = 0
        for product_id, qty in cart_items.items():
            cursor.execute("SELECT price FROM Products WHERE id = ?", (int(product_id),))
            row = cursor.fetchone()
            if row:
                total += float(row[0]) * qty

        bonus_used = 0
        if use_bonus and session.get('user'):
            cursor.execute("SELECT bonus_points FROM Users WHERE id = ?", (session['user']['id'],))
            row = cursor.fetchone()
            if row and row[0] > 0:
                bonus_used = min(row[0], int(total))
                total -= bonus_used

        cursor.execute(
            "INSERT INTO Orders (user_id, total_price, status) VALUES (?, ?, ?)",
            (session.get('user', {}).get('id'), int(total), 'В обработке')
        )
        conn.commit()

        if bonus_used > 0 and session.get('user'):
            cursor.execute(
                "UPDATE Users SET bonus_points = bonus_points - ? WHERE id = ?",
                (bonus_used, session['user']['id'])
            )
            conn.commit()

        session.pop('cart', None)
        conn.close()

        return render_template('checkout.html', success=True, total=total, bonus_used=bonus_used)

    cart_items = session.get('cart', {})
    items = []
    total = 0
    if cart_items:
        conn = get_db()
        if conn:
            cursor = conn.cursor()
            for product_id, qty in cart_items.items():
                cursor.execute("SELECT * FROM Products WHERE id = ?", (int(product_id),))
                row = cursor.fetchone()
                if row:
                    prod = row_to_dict(cursor, row)
                    item_total = float(prod['price']) * qty
                    total += item_total
                    items.append({'product': prod, 'quantity': qty, 'item_total': item_total})
            conn.close()

    user = None
    if session.get('user'):
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM Users WHERE id = ?", (session['user']['id'],))
        row = cursor.fetchone()
        if row:
            user = row_to_dict(cursor, row)
        conn.close()

    return render_template('checkout.html', items=items, total=total, user=user)


# ========== ОТЗЫВЫ ==========
@app.route('/add_review/<int:product_id>', methods=['POST'])
def add_review(product_id):
    text = request.form.get('text', '').strip()
    rating = int(request.form.get('rating', 5))
    rating = max(1, min(5, rating))

    if not text:
        return redirect(url_for('product', product_id=product_id))

    user_id = session.get('user', {}).get('id')

    conn = get_db()
    if conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO Reviews (product_id, user_id, rating, review_text) VALUES (?, ?, ?, ?)",
            (product_id, user_id, rating, text)
        )
        conn.commit()
        conn.close()
    return redirect(url_for('product', product_id=product_id))


# ========== ЗАПУСК ==========
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)