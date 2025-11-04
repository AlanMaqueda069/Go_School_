from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_socketio import SocketIO, join_room, leave_room, emit
import config, db_manager, mysql.connector, time
from werkzeug.security import check_password_hash, generate_password_hash
from functools import wraps

app = Flask(__name__, template_folder='app/templates', static_folder='app/static', static_url_path='/static')
app.config['SECRET_KEY'] = config.SECRET_KEY
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='eventlet')

def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if 'user' not in session:
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated

@app.route('/')
def root():
    return redirect(url_for('login'))

@app.route('/login')
def login():
    return render_template('login.html')

@app.route('/api/create_tenant', methods=['POST'])
def api_create_tenant():
    data = request.get_json() or {}
    tenant_name = data.get('tenant_name'); admin_name = data.get('admin_name'); admin_email = data.get('admin_email'); admin_password = data.get('admin_password')
    if not all([tenant_name, admin_name, admin_email, admin_password]):
        return jsonify({'error':'Faltan campos'}), 400
    try:
        res = db_manager.create_tenant(tenant_name, admin_name, admin_email, admin_password)
        return jsonify({'status':'ok','tenant_id':res['tenant_id'],'db_name':res['db_name']})
    except Exception as e:
        return jsonify({'error':str(e)}), 500

@app.route('/api/login', methods=['POST'])
def api_login():
    data = request.get_json() or {}
    email = data.get('email'); password = data.get('password')
    if not email or not password:
        return jsonify({'error':'Faltan credenciales'}), 400
    db_manager.ensure_master_db()
    cnx = mysql.connector.connect(host=config.MYSQL_HOST, port=config.MYSQL_PORT, user=config.MYSQL_USER, password=config.MYSQL_PASSWORD, database=config.MASTER_DB)
    cur = cnx.cursor(dictionary=True)
    cur.execute('SELECT * FROM users WHERE email=%s', (email,))
    user = cur.fetchone(); cur.close(); cnx.close()
    if not user or not check_password_hash(user['password_hash'], password):
        return jsonify({'error':'Credenciales inválidas'}), 401
    session['user'] = {'id': user['id'], 'name': user['name'], 'email': user['email'], 'role': user['role']}
    db_name = db_manager.get_tenant_db_name_by_email(email); session['db_name'] = db_name
    return jsonify({'status':'ok','user':session['user']})

@app.route('/dashboard')
@login_required
def dashboard():
    role = session['user']['role']
    if role == 'admin':
        return render_template('dashboard_admin.html', user=session['user'])
    elif role == 'admin' or role == 'parent' or role == 'padre' or role == 'father':
        return render_template('dashboard_parent.html', user=session['user'])
    else:
        return render_template('dashboard_parent.html', user=session['user'])

@app.route('/driver')
@login_required
def driver_panel():
    return render_template('driver.html', user=session['user'])

@socketio.on('join')
def on_join(data):
    room = data.get('room')
    join_room(room)
    emit('status', {'msg':'joined '+room}, room=room)

@socketio.on('leave')
def on_leave(data):
    room = data.get('room')
    leave_room(room)
    emit('status', {'msg':'left '+room}, room=room)

@socketio.on('location_update')
def on_location(data):
    room = data.get('room')
    owner = data.get('owner','vehiculo')
    lat = data.get('lat'); lon = data.get('lon'); ts = data.get('ts') or int(time.time())
    try:
        cnx = mysql.connector.connect(host=config.MYSQL_HOST, port=config.MYSQL_PORT, user=config.MYSQL_USER, password=config.MYSQL_PASSWORD, database=room)
        cur = cnx.cursor()
        cur.execute('INSERT INTO locations (owner, lat, lon, ts) VALUES (%s,%s,%s,%s)', (owner, float(lat), float(lon), int(ts)))
        cnx.commit(); cur.close(); cnx.close()
    except Exception as e:
        print('DB persist error', e)
    emit('location_broadcast', {'owner': owner, 'lat': lat, 'lon': lon, 'ts': ts}, room=room)

@app.route('/api/list_tenants', methods=['GET'])
@login_required
def api_list_tenants():
    if session['user']['role'] != 'admin':
        return jsonify({'error':'Forbidden'}), 403
    cnx = mysql.connector.connect(host=config.MYSQL_HOST, port=config.MYSQL_PORT, user=config.MYSQL_USER, password=config.MYSQL_PASSWORD, database=config.MASTER_DB)
    cur = cnx.cursor(dictionary=True)
    cur.execute('SELECT id, name, db_name, admin_email, created_at FROM tenants ORDER BY id DESC')
    rows = cur.fetchall()
    cur.close(); cnx.close()
    return jsonify(rows)


if __name__ == '__main__':
    db_manager.ensure_master_db()
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)
