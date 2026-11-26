from flask import Flask, render_template, request, redirect, session, flash, url_for, jsonify, send_from_directory
import mysql.connector
import pandas as pd
import os
from datetime import datetime

app = Flask(__name__)
app.secret_key = 'secret123'
UPLOAD_FOLDER = 'uploads'
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

# --- DATABASE CONFIG ---

DB_CONFIG={
    'host':os.environ.get('DB_HOST','localhost'),
    'user':os.environ.get('DB_USER','root'),
    'password':os.environ.get('DB_PASSWORD',''),
    'database':os.environ.get('DB_NAME','leave_system')
}


def get_db():
    conn = mysql.connector.connect(**DB_CONFIG)
    return conn

def init_db():
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("""CREATE TABLE IF NOT EXISTS staff (
        id INT AUTO_INCREMENT PRIMARY KEY,
        username VARCHAR(50) UNIQUE, password VARCHAR(50),
        name VARCHAR(100), phone VARCHAR(20), subject VARCHAR(100), role VARCHAR(20) DEFAULT 'teacher',
        hod_id INT
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS timetable (
        id INT AUTO_INCREMENT PRIMARY KEY,
        staff_id INT, staff_name VARCHAR(100), day VARCHAR(20),
        period_time VARCHAR(50), subject_class VARCHAR(100)
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS leave_requests (
        id INT AUTO_INCREMENT PRIMARY KEY,
        staff_id INT, leave_date DATE, reason VARCHAR(200), status VARCHAR(20) DEFAULT 'Pending'
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS replacements (
        id INT AUTO_INCREMENT PRIMARY KEY,
        leave_id INT, original_staff_id INT, replacement_staff_id INT,
        date DATE, period_time VARCHAR(50), subject_class VARCHAR(100)
    )""")
    cur.execute("""CREATE TABLE IF NOT EXISTS notifications (
        id INT AUTO_INCREMENT PRIMARY KEY,
        staff_id INT, message VARCHAR(500), is_read TINYINT DEFAULT 0,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )""")
    conn.commit()
    # Ensure HOD exists
    cur.execute("SELECT * FROM staff WHERE username='hod'")
    if not cur.fetchone():
        cur.execute("INSERT INTO staff (name, username, password, role) VALUES ('HOD', 'hod', 'hod123', 'hod')")
        conn.commit()
    cur.close()
    conn.close()

init_db()

# --- PWA MANIFEST ---
@app.route('/manifest.json')
def manifest():
    return send_from_directory('static', 'manifest.json', mimetype='application/manifest+json')

# --- LOGIN ---
@app.route('/')
def index():
    return redirect('/login')

@app.route('/login', methods=['GET','POST'])
def login():
    msg = ""
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        role = request.form.get('role')

        conn = get_db()
        cur = conn.cursor(dictionary=True)
        cur.execute("SELECT * FROM staff WHERE username=%s AND password=%s", (username, password))
        user = cur.fetchone()
        cur.close(); conn.close()

        if user:
            user_role = user['role']
            user_id = user['id']
            session['user_id'] = user_id
            session['staff_id'] = user_id
            session['username'] = username
            session['name'] = user['name']  # FIXED: was missing
            session['role'] = user_role

                # Line 97-108 Replace with:
            if role == 'admin':
                if user_role in ['super_admin', 'hod', 'admin']:
                    return redirect('/hod')
                else:
                    msg = "You are not Admin / HOD!"

            else: # Teacher button
                if user_role in ['teacher', 'staff', 'hod']: # <-- FIX: Added 'staff' and 'hod'
                    return redirect('/teacher')
                else:
                    msg = "Please select Admin option for HOD!"
        else:
            msg = "Invalid Username or Password!"
    return render_template('login.html', msg=msg)

@app.route('/logout')
def logout():
    session.clear()
    return redirect('/login')

# --- HOD DASHBOARD - FINAL CORRECTED ---
@app.route('/hod', methods=['GET','POST'])
def hod():
    if 'staff_id' not in session or session.get('role') != 'hod':
        return redirect('/login')
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)

    if request.method == 'POST' and 'add_staff' in request.form:
        cur.execute("INSERT INTO staff (name, username, password, phone, subject, role, hod_id) VALUES (%s,%s,%s,%s,%s,%s,%s)", 
            (request.form['name'], request.form['username'], request.form['password'], request.form['phone'], request.form['subject'], request.form['role'], session['staff_id']))
        conn.commit()
        flash("Staff Added")
        cur.close(); conn.close()
        return redirect('/hod')

    if request.method == 'POST' and 'upload' in request.files:
        file = request.files['upload']
        if file.filename != '':
            path = os.path.join(UPLOAD_FOLDER, file.filename)
            file.save(path)
            count = 0
            import random, openpyxl
            
            try:
                df = pd.read_excel(path)
                df.columns = [str(c).strip().lower().replace(' ', '_') for c in df.columns]
                
                if 'staff_name' in df.columns:
                    day_map = {'MON':'Monday','TUE':'Tuesday','WED':'Wednesday','THU':'Thursday','FRI':'Friday','SAT':'Saturday'}
                    for _, row in df.iterrows():
                        staff_name = str(row.get('staff_name', '')).strip()
                        day_raw = str(row.get('day', '')).strip().upper()
                        period_time = str(row.get('period_time', '')).strip()
                        subject_class = str(row.get('subject_class', '')).strip()
                        if staff_name.lower() in ['nan','']: continue
                        if subject_class.lower() in ['nan','']: continue
                        
                        day_full = day_map.get(day_raw, day_raw.title())
                        
                        cur.execute("SELECT id FROM staff WHERE name=%s AND hod_id=%s", (staff_name, session['staff_id']))
                        s = cur.fetchone()
                        if s:
                            staff_id = s['id']
                        else:
                            base_username = staff_name.split()[0].lower().replace('.','')
                            username = base_username
                            cur.execute("SELECT id FROM staff WHERE username=%s", (username,))
                            c = 1
                            while cur.fetchone():
                                username = f"{base_username}{c}"
                                cur.execute("SELECT id FROM staff WHERE username=%s", (username,))
                                c += 1
                            unique_pass = f"{base_username}{random.randint(1000,9999)}"
                            cur.execute("INSERT INTO staff (name, username, password, hod_id, role) VALUES (%s,%s,%s,%s,%s)", (staff_name, username, unique_pass, session['staff_id'], 'staff'))
                            staff_id = cur.lastrowid
                        
                        cur.execute("INSERT INTO timetable (staff_id, staff_name, day, period_time, subject_class) VALUES (%s,%s,%s,%s,%s)", (staff_id, staff_name, day_full, period_time, subject_class))
                        count += 1
                else:
                    raise ValueError("Wide format")

            except Exception as e:
                print(f"Standard format failed: {e}, trying Wide format...")
                wb = openpyxl.load_workbook(path)
                ws = wb.active
                
                day_map = {'MON':'Monday','TUE':'Tuesday','WED':'Wednesday','THU':'Thursday','FRI':'Friday','SAT':'Saturday'}
                staff_name = "Unknown"
                time_slots = []
                # After Line ~70

                '''# Add this inside Day Row section, before insert:
                if staff_name == "Unknown":
                time_slots=[]'''
                
                for row in ws.iter_rows(values_only=True):
                    if not row or all(v is None for v in row): continue
                    clean_row = [str(v).strip() if v is not None else "" for v in row]
                    row_text = " ".join(clean_row).upper()
                    if not row_text.strip(): continue

                    # 1. Staff Name
                    for v in clean_row:
                        if not v: continue
                        if any(x in v for x in ['Ms.', 'Mrs.', 'Mr.', 'Dr.']) or ('-' in v and len(v) > 10):
                            temp = v.split('-')[0]
                            for prefix in ['Ms.', 'Mrs.', 'Mrs', 'Mr.', 'Dr.']:
                                temp = temp.replace(prefix, '')
                            if len(temp.strip()) > 2:
                                staff_name = temp.strip()
                            break
                    
                    # 2. Time Header
                    if 'DAY' in row_text:
                        day_idx = -1
                        for i, val in enumerate(clean_row):
                            if 'DAY' in val.upper():
                                day_idx = i
                                break
                        if day_idx != -1:
                            time_slots = [t for t in clean_row[day_idx+1:] if t != "" and t.lower() != 'none']
                        continue
                    
                    # 3. Day Row
                    first_non_empty = next((c for c in clean_row if c != ""), "")
                    if first_non_empty.upper() in day_map:
                        if not time_slots: continue
                        if staff_name == "Unknown": continue
                        day_full = day_map[first_non_empty.upper()]
                        subjects = clean_row[1:]
                        
                        for idx, subject_class in enumerate(subjects):
                            if idx >= len(time_slots): break
                            period_time = time_slots[idx]
                            subject_class = subject_class.strip()
                            if subject_class in ['', 'None', 'RECESS'] or len(subject_class) < 2: continue
                            
                            cur.execute("SELECT id FROM staff WHERE name=%s AND hod_id=%s", (staff_name, session['staff_id']))
                            s = cur.fetchone()
                            if s:
                                staff_id = s['id']
                            else:
                                base_username = staff_name.split()[0].lower().replace('.','')
                                username = base_username
                                cur.execute("SELECT id FROM staff WHERE username=%s", (username,))
                                c = 1
                                while cur.fetchone():
                                    username = f"{base_username}{c}"
                                    cur.execute("SELECT id FROM staff WHERE username=%s", (username,))
                                    c += 1
                                unique_pass = f"{base_username}{random.randint(1000,9999)}"
                                cur.execute("INSERT INTO staff (name, username, password, hod_id, role) VALUES (%s,%s,%s,%s,%s)", (staff_name, username, unique_pass, session['staff_id'], 'staff'))
                                staff_id = cur.lastrowid
                            
                            cur.execute("INSERT INTO timetable (staff_id, staff_name, day, period_time, subject_class) VALUES (%s,%s,%s,%s,%s)", (staff_id, staff_name, day_full, str(period_time), str(subject_class)))
                            count += 1

            conn.commit()
            flash(f"Timetable Uploaded! {count} lectures added.")
            cur.close(); conn.close()
            return redirect('/hod')

    cur.execute("SELECT * FROM staff WHERE hod_id=%s", (session['staff_id'],))
    all_staff = cur.fetchall()
    cur.execute("SELECT l.*, s.name FROM leave_requests l JOIN staff s ON l.staff_id=s.id WHERE s.hod_id=%s ORDER BY l.id DESC", (session['staff_id'],))
    leaves = cur.fetchall()
    cur.execute("SELECT r.*, s1.name as orig_name, s2.name as repl_name FROM replacements r LEFT JOIN staff s1 ON r.original_staff_id=s1.id LEFT JOIN staff s2 ON r.replacement_staff_id=s2.id WHERE s1.hod_id=%s ORDER BY r.id DESC", (session['staff_id'],))
    replacements = cur.fetchall()
    cur.close(); conn.close()
    return render_template('hod.html', staff=all_staff, leaves=leaves, replacements=replacements)


# --- DELETE SINGLE TIMETABLE ---
@app.route('/delete_timetable/<int:tid>')
def delete_timetable(tid):
    if 'staff_id' not in session or session.get('role') != 'hod':
        return redirect('/login')
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM timetable WHERE id=%s", (tid,))
    conn.commit()
    cur.close(); conn.close()
    flash("Lecture Deleted")
    return redirect('/hod')

# --- CLEAR ALL TIMETABLE FOR THIS HOD ---
@app.route('/clear_timetable')
def clear_timetable():
    if 'staff_id' not in session or session.get('role') != 'hod':
        return redirect('/login')
    conn = get_db()
    cur = conn.cursor()
    # FIXED: Delete timetable of ALL staff under this HOD
    cur.execute("DELETE FROM timetable WHERE staff_id IN (SELECT id FROM staff WHERE hod_id=%s)", (session['staff_id'],))
    cur.execute("DELETE FROM replacements WHERE original_staff_id IN (SELECT id FROM staff WHERE hod_id=%s) OR replacement_staff_id IN (SELECT id FROM staff WHERE hod_id=%s)", (session['staff_id'], session['staff_id']))
    cur.execute("DELETE FROM leave_requests WHERE staff_id IN (SELECT id FROM staff WHERE hod_id=%s)", (session['staff_id'],))
    conn.commit()
    cur.close(); conn.close()
    flash("All Timetables Deleted For This Semester")
    return redirect('/hod')

@app.route('/new_semester', methods=['POST'])
def new_semester():
    if 'staff_id' not in session or session.get('role') != 'hod':
        return redirect('/login')
    
    action = request.form.get('action')
    conn = get_db()
    cur = conn.cursor()
    
    if action == 'timetable_only':
        cur.execute("DELETE FROM timetable WHERE staff_id IN (SELECT id FROM staff WHERE hod_id=%s)", (session['staff_id'],))
        cur.execute("DELETE FROM replacements WHERE original_staff_id IN (SELECT id FROM staff WHERE hod_id=%s) OR replacement_staff_id IN (SELECT id FROM staff WHERE hod_id=%s)", (session['staff_id'], session['staff_id']))
        conn.commit()
        flash("New Semester Started - Timetables deleted, Teachers kept")
    
    elif action == 'full_reset':
        my_id = session['staff_id']
        cur.execute("DELETE FROM timetable")
        cur.execute("DELETE FROM leave_requests")
        cur.execute("DELETE FROM replacements")
        cur.execute("DELETE FROM staff WHERE id != %s AND role='staff'", (my_id,))
        conn.commit()
        flash("Full Reset Done - All old teachers and timetables deleted!")

    cur.close(); conn.close()
    return redirect('/hod')

# --- DELETE SINGLE TEACHER ---
@app.route('/delete_staff/<int:sid>')
def delete_staff(sid):
    if 'staff_id' not in session or session.get('role') != 'hod':
        return redirect('/login')
    conn = get_db()
    cur = conn.cursor()
    cur.execute("DELETE FROM timetable WHERE staff_id=%s", (sid,))
    cur.execute("DELETE FROM leave_requests WHERE staff_id=%s", (sid,))
    cur.execute("DELETE FROM replacements WHERE original_staff_id=%s OR replacement_staff_id=%s", (sid, sid))
    cur.execute("DELETE FROM staff WHERE id=%s AND hod_id=%s", (sid, session['staff_id']))
    conn.commit()
    cur.close(); conn.close()
    flash("Teacher Deleted")
    return redirect('/hod')

# --- TEACHER DASHBOARD ---
@app.route('/teacher')
def teacher():
    if 'user_id' not in session:
        return redirect('/login')
    sid = session['staff_id']
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("SELECT * FROM timetable WHERE staff_id=%s", (sid,))
    timetable = cur.fetchall()
    cur.execute("SELECT * FROM leave_requests WHERE staff_id=%s ORDER BY id DESC", (sid,))
    leaves = cur.fetchall()
    cur.execute("SELECT * FROM notifications WHERE staff_id=%s ORDER BY created_at DESC LIMIT 5", (sid,))
    notifications = cur.fetchall()
    cur.execute("SELECT * FROM replacements WHERE replacement_staff_id=%s ORDER BY date", (sid,))
    my_replacements = cur.fetchall()
    cur.execute("SELECT r.*, s.name AS replacement_name FROM replacements r LEFT JOIN staff s ON r.replacement_staff_id = s.id WHERE r.original_staff_id=%s AND r.date >= CURDATE() ORDER BY r.date ASC", (sid,))
    my_leave_cover = cur.fetchall()
    cur.execute("SELECT r.*, s.name AS replacement_name FROM replacements r LEFT JOIN staff s ON r.replacement_staff_id = s.id WHERE r.original_staff_id=%s ORDER BY r.date DESC", (sid,))
    my_leave_history = cur.fetchall()
    cur.close(); conn.close()
    return render_template('teacher.html', timetable=timetable, leaves=leaves, notifications=notifications, my_replacements=my_replacements, my_leave_cover=my_leave_cover, my_leave_history=my_leave_history)

# --- CENTRAL ADMIN ---
@app.route('/admin', methods=['GET','POST'])
def admin_dashboard():
    if 'user_id' not in session or session.get('role') != 'super_admin':
        return redirect('/login')
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    if request.method == 'POST' and 'add_hod' in request.form:
        cur.execute("INSERT INTO staff (name, username, password, role) VALUES (%s,%s,%s,'hod')", (request.form['name'], request.form['username'], request.form['password']))
        conn.commit()
        flash("HOD Created Successfully ✅")
        cur.close(); conn.close()
        return redirect('/admin')
    cur.execute("SELECT * FROM staff WHERE role='hod'")
    hods = cur.fetchall()
    cur.execute("SELECT * FROM staff WHERE role='teacher'")
    all_staff = cur.fetchall()
    cur.execute("SELECT * FROM leave_requests ORDER BY id DESC")
    all_leaves = cur.fetchall()
    cur.close(); conn.close()
    return render_template('admin.html', hods=hods, staff=all_staff, leaves=all_leaves)
    
@app.route('/apply_leave', methods=['POST'])
def apply_leave():
    if 'user_id' not in session:
        return redirect('/login')
    staff_id = session['user_id']
    leave_date = request.form['leave_date']
    reason = request.form['reason']
    day = datetime.strptime(leave_date, '%Y-%m-%d').strftime('%A')
    
    conn = get_db()
    cur = conn.cursor(dictionary=True)
    cur.execute("INSERT INTO leave_requests (staff_id, leave_date, reason, status) VALUES (%s,%s,%s,'Pending')", (staff_id, leave_date, reason))
    leave_id = cur.lastrowid

    # Re-assign old duties
    cur.execute("SELECT * FROM replacements WHERE replacement_staff_id=%s AND date=%s", (staff_id, leave_date))
    my_old_duties = cur.fetchall()
    for duty in my_old_duties:
        cur.execute("SELECT id, name FROM staff WHERE id != %s AND role='staff' AND id NOT IN (SELECT staff_id FROM leave_requests WHERE leave_date=%s AND status IN ('Approved','Pending')) AND id NOT IN (SELECT replacement_staff_id FROM replacements WHERE date=%s AND period_time=%s) AND id NOT IN (SELECT staff_id FROM timetable WHERE day=%s AND period_time=%s) LIMIT 1", (staff_id, leave_date, leave_date, duty['period_time'], day, duty['period_time']))
        new_teacher = cur.fetchone()
        if new_teacher:
            cur.execute("UPDATE replacements SET replacement_staff_id=%s WHERE id=%s", (new_teacher['id'], duty['id']))
            cur.execute("INSERT INTO notifications (staff_id, message) VALUES (%s, %s)", (new_teacher['id'], f"You are assigned as replacement for {duty['subject_class']} on {leave_date} - {duty['period_time']}"))
        else:
            cur.execute("DELETE FROM replacements WHERE id=%s", (duty['id'],))
    
    cur.execute("SELECT * FROM timetable WHERE staff_id=%s AND day=%s", (staff_id, day))
    my_lectures = cur.fetchall()
    assigned = []
    for lec in my_lectures:
        cur.execute("SELECT id, name FROM staff WHERE id != %s AND role='staff' AND id NOT IN (SELECT staff_id FROM leave_requests WHERE leave_date=%s AND status IN ('Approved','Pending')) AND id NOT IN (SELECT replacement_staff_id FROM replacements WHERE date=%s AND period_time=%s) AND id NOT IN (SELECT staff_id FROM timetable WHERE day=%s AND period_time=%s) LIMIT 1", (staff_id, leave_date, leave_date, lec['period_time'], day, lec['period_time']))
        free_teacher = cur.fetchone()
        if free_teacher:
            cur.execute("INSERT INTO replacements (leave_id, original_staff_id, replacement_staff_id, date, period_time, subject_class) VALUES (%s,%s,%s,%s,%s,%s)", (leave_id, staff_id, free_teacher['id'], leave_date, lec['period_time'], lec['subject_class']))
            cur.execute("INSERT INTO notifications (staff_id, message) VALUES (%s,%s)", (free_teacher['id'], f"You are assigned as replacement for {session.get('name','Teacher')} on {leave_date} - {lec['period_time']} - {lec['subject_class']}"))
            assigned.append(free_teacher['name'] + " for " + lec['period_time'])
    if assigned:
        cur.execute("UPDATE leave_requests SET status='Approved' WHERE id=%s", (leave_id,))
    else:
        cur.execute("UPDATE leave_requests SET status='Pending' WHERE id=%s", (leave_id,))
    conn.commit()
    cur.close(); conn.close()
    flash(f"Leave applied! Auto-assigned: {', '.join(assigned) if assigned else 'No free teacher found'}")
    return redirect('/teacher')

@app.route('/approve_leave/<int:lid>')
def approve_leave(lid):
    if session.get('role') == 'hod':
        conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE leave_requests SET status='Approved' WHERE id=%s", (lid,))
        conn.commit(); cur.close(); conn.close()
    return redirect('/hod')

@app.route('/reject_leave/<int:lid>')
def reject_leave(lid):
    if session.get('role') == 'hod':
        conn = get_db(); cur = conn.cursor()
        cur.execute("UPDATE leave_requests SET status='Rejected' WHERE id=%s", (lid,))
        conn.commit(); cur.close(); conn.close()
    return redirect('/hod')

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5000)