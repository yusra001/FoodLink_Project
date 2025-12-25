from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from datetime import timedelta

app = Flask(__name__)
app.secret_key = "secret_key"
app.permanent_session_lifetime = timedelta(days=7) # Feature: 7 Din tak login rahega

def get_db_connection():
    conn = sqlite3.connect('foodlink.db')
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    c = conn.cursor()
    
    # Users Table
    c.execute('''CREATE TABLE IF NOT EXISTS users 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  name TEXT, email TEXT UNIQUE, password TEXT, role TEXT,
                  is_approved INTEGER DEFAULT 1)''')
    
    # Donations Table (New Columns: food_type, shelf_life)
    c.execute('''CREATE TABLE IF NOT EXISTS donations 
                 (id INTEGER PRIMARY KEY AUTOINCREMENT, 
                  donor_name TEXT, food_name TEXT, quantity TEXT, 
                  food_type TEXT, shelf_life TEXT,
                  address TEXT, phone TEXT, 
                  drop_address TEXT DEFAULT 'Waiting for Assignment',
                  status TEXT DEFAULT 'Pending', 
                  assigned_to TEXT DEFAULT NULL,
                  requested_by TEXT DEFAULT NULL)''') 
    conn.commit()
    conn.close()

init_db()

# --- ROUTES ---

@app.route('/')
def index():
    conn = get_db_connection()
    available_food = conn.execute("SELECT * FROM donations WHERE status = 'Pending'").fetchall()
    conn.close()
    return render_template('index.html', available_food=available_food)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form['name']
        email = request.form['email']
        password = request.form['password']
        role = request.form['role']
        is_approved = 0 if role == 'Volunteer' else 1
        
        try:
            conn = get_db_connection()
            conn.execute("INSERT INTO users (name, email, password, role, is_approved) VALUES (?, ?, ?, ?, ?)", 
                      (name, email, password, role, is_approved))
            conn.commit()
            conn.close()
            
            if role == 'Volunteer':
                flash("Registration Successful! Wait for Admin Approval.", "warning")
            else:
                flash("Account created! Please Login.", "success")
            return redirect(url_for('login'))
        except:
            flash("Email already exists!", "danger")
            return redirect(url_for('register'))
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form['email']
        password = request.form['password']
        conn = get_db_connection()
        user = conn.execute("SELECT * FROM users WHERE email = ? AND password = ?", (email, password)).fetchone()
        conn.close()
        
        if user:
            if user['role'] == 'Volunteer' and user['is_approved'] == 0:
                flash("Your account is pending Admin Approval.", "warning")
                return render_template('login.html')
            
            session.permanent = True  # Feature: Session Permanent
            session['user_name'] = user['name']
            session['role'] = user['role']
            return redirect(url_for('dashboard'))
        else:
            flash("Wrong Email or Password!", "danger")
    return render_template('login.html')

@app.route('/dashboard')
def dashboard():
    if 'user_name' not in session:
        return redirect(url_for('login'))
    
    role = session['role']
    conn = get_db_connection()
    
    if role == 'Admin':
        donations = conn.execute("SELECT * FROM donations").fetchall()
        active_volunteers = conn.execute("SELECT name FROM users WHERE role='Volunteer' AND is_approved=1").fetchall()
        pending_volunteers = conn.execute("SELECT * FROM users WHERE role='Volunteer' AND is_approved=0").fetchall()
        conn.close()
        return render_template('dashboard_admin.html', user_name=session['user_name'], donations=donations, 
                               volunteers=active_volunteers, pending_volunteers=pending_volunteers)

    elif role == 'Volunteer':
        my_tasks = conn.execute("SELECT * FROM donations WHERE assigned_to = ?", (session['user_name'],)).fetchall()
        conn.close()
        return render_template('dashboard_volunteer.html', user_name=session['user_name'], tasks=my_tasks)
    
    elif role == 'Receiver':
        available_food = conn.execute("SELECT * FROM donations WHERE status = 'Pending'").fetchall()
        my_requests = conn.execute("SELECT * FROM donations WHERE requested_by = ?", (session['user_name'],)).fetchall()
        conn.close()
        return render_template('dashboard_receiver.html', user_name=session['user_name'], available_food=available_food, my_requests=my_requests)

    else: 
        my_history = conn.execute("SELECT * FROM donations WHERE donor_name = ?", (session['user_name'],)).fetchall()
        conn.close()
        return render_template('dashboard_donor.html', user_name=session['user_name'], history=my_history)

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

@app.route('/donate', methods=['GET', 'POST'])
def donate():
    if request.method == 'POST':
        # New Features: Food Type & Shelf Life
        food_name = request.form['food_name']
        quantity = request.form['quantity']
        food_type = request.form['food_type'] 
        shelf_life = request.form['shelf_life']
        address = request.form['address']
        phone = request.form['phone']
        donor_name = session['user_name']
        
        conn = get_db_connection()
        conn.execute('''INSERT INTO donations (donor_name, food_name, quantity, food_type, shelf_life, address, phone) 
                        VALUES (?, ?, ?, ?, ?, ?, ?)''',
                  (donor_name, food_name, quantity, food_type, shelf_life, address, phone))
        conn.commit()
        conn.close()
        flash("Donation Listed Successfully!", "success")
        return redirect(url_for('dashboard'))
    return render_template('donate.html')

@app.route('/approve_volunteer/<int:user_id>')
def approve_volunteer(user_id):
    if 'role' in session and session['role'] == 'Admin':
        conn = get_db_connection()
        conn.execute("UPDATE users SET is_approved = 1 WHERE id = ?", (user_id,))
        conn.commit()
        conn.close()
        flash("Volunteer Approved Successfully!", "success")
    return redirect(url_for('dashboard'))

@app.route('/request_food/<int:donation_id>', methods=['POST'])
def request_food(donation_id):
    if 'role' in session and session['role'] == 'Receiver':
        receiver_name = session['user_name']
        pickup_type = request.form.get('pickup_type')
        
        conn = get_db_connection()
        if pickup_type == 'self':
            conn.execute("UPDATE donations SET status = 'Assigned', requested_by = ?, assigned_to = ?, drop_address = 'Self Pickup by Receiver' WHERE id = ?", 
                         (receiver_name, receiver_name + " (Self)", donation_id))
            flash("Item Claimed! Please go and pick it up.", "success")
        else:
            conn.execute("UPDATE donations SET status = 'Requested', requested_by = ?, drop_address = ? WHERE id = ?", 
                         (receiver_name, receiver_name + " (Receiver)", donation_id))
            flash("Request Sent! Admin will assign a volunteer.", "info")
        conn.commit()
        conn.close()
    return redirect(url_for('dashboard'))

@app.route('/assign/<int:donation_id>', methods=['POST'])
def assign_volunteer(donation_id):
    volunteer_name = request.form['volunteer_name']
    drop_address = request.form['drop_address'] 
    conn = get_db_connection()
    conn.execute("UPDATE donations SET assigned_to = ?, drop_address = ?, status = 'Assigned' WHERE id = ?", 
                 (volunteer_name, drop_address, donation_id))
    conn.commit()
    conn.close()
    flash("Task Assigned Successfully!", "success")
    return redirect(url_for('dashboard'))

@app.route('/delivered/<int:donation_id>')
def mark_delivered(donation_id):
    conn = get_db_connection()
    conn.execute("UPDATE donations SET status = 'Delivered' WHERE id = ?", (donation_id,))
    conn.commit()
    conn.close()
    flash("Delivery Marked Complete!", "success")
    return redirect(url_for('dashboard'))

@app.route('/delete/<int:donation_id>')
def delete_donation(donation_id):
    if 'role' in session and session['role'] == 'Admin':
        conn = get_db_connection()
        conn.execute("DELETE FROM donations WHERE id = ?", (donation_id,))
        conn.commit()
        conn.close()
        flash("Entry Deleted!", "warning")
    return redirect(url_for('dashboard'))

if __name__ == '__main__':
    app.run(debug=True)