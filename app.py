from flask import Flask, render_template, request, redirect, url_for, session, flash
import sqlite3
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = "ganti-dengan-kunci-rahasia-sendiri"
DB = "database.db"

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      nama TEXT NOT NULL, username TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL, role TEXT NOT NULL, nim TEXT
    );
    CREATE TABLE IF NOT EXISTS mahasiswa (
      id INTEGER PRIMARY KEY AUTOINCREMENT, nim TEXT UNIQUE NOT NULL,
      nama TEXT NOT NULL, jk TEXT, alamat TEXT, prodi TEXT, email TEXT, no_hp TEXT
    );
    CREATE TABLE IF NOT EXISTS dosen (
      id INTEGER PRIMARY KEY AUTOINCREMENT, nidn TEXT UNIQUE NOT NULL,
      nama TEXT NOT NULL, alamat TEXT, email TEXT, no_hp TEXT
    );
    CREATE TABLE IF NOT EXISTS matakuliah (
      id INTEGER PRIMARY KEY AUTOINCREMENT, kode TEXT UNIQUE NOT NULL,
      nama TEXT NOT NULL, sks INTEGER NOT NULL, semester INTEGER NOT NULL
    );
    CREATE TABLE IF NOT EXISTS jadwal (
      id INTEGER PRIMARY KEY AUTOINCREMENT, matakuliah_id INTEGER NOT NULL,
      dosen_id INTEGER NOT NULL, hari TEXT NOT NULL, jam TEXT NOT NULL,
      ruangan TEXT NOT NULL,
      FOREIGN KEY(matakuliah_id) REFERENCES matakuliah(id),
      FOREIGN KEY(dosen_id) REFERENCES dosen(id)
    );
    CREATE TABLE IF NOT EXISTS nilai (
      id INTEGER PRIMARY KEY AUTOINCREMENT, mahasiswa_id INTEGER NOT NULL,
      matakuliah_id INTEGER NOT NULL, nilai TEXT NOT NULL,
      FOREIGN KEY(mahasiswa_id) REFERENCES mahasiswa(id),
      FOREIGN KEY(matakuliah_id) REFERENCES matakuliah(id)
    );
    """)
    # Akun awal: admin / admin123. Ganti password setelah login.
    admin = con.execute("SELECT id FROM users WHERE username='admin'").fetchone()
    if not admin:
        con.execute("INSERT INTO users(nama,username,password,role) VALUES(?,?,?,?)",
                    ("Administrator", "admin", generate_password_hash("admin123"), "admin"))
    con.commit()
    con.close()

def login_required(role=None):
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            if "user_id" not in session:
                return redirect(url_for("login"))
            if role and session.get("role") != role:
                flash("Halaman ini hanya untuk " + role + ".", "error")
                return redirect(url_for("dashboard"))
            return fn(*args, **kwargs)
        return wrapper
    return deco

@app.route("/")
def index():
    return redirect(url_for("dashboard") if "user_id" in session else url_for("login"))

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form["username"].strip()
        password = request.form["password"]
        con = db()
        user = con.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        con.close()
        if user and check_password_hash(user["password"], password):
            session.update(user_id=user["id"], nama=user["nama"], role=user["role"], nim=user["nim"])
            return redirect(url_for("dashboard"))
        flash("Username atau password salah.", "error")
    return render_template("login.html")

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        nama = request.form["nama"].strip()
        nim = request.form["nim"].strip()
        username = request.form["username"].strip()
        password = request.form["password"]
        con = db()
        try:
            con.execute("INSERT INTO mahasiswa(nim,nama,email,prodi) VALUES(?,?,?,?)",
                        (nim, nama, request.form.get("email",""), request.form.get("prodi","")))
            con.execute("INSERT INTO users(nama,username,password,role,nim) VALUES(?,?,?,?,?)",
                        (nama, username, generate_password_hash(password), "mahasiswa", nim))
            con.commit()
            flash("Registrasi berhasil. Silakan login.", "success")
            return redirect(url_for("login"))
        except sqlite3.IntegrityError:
            con.rollback()
            flash("NIM atau username sudah terdaftar.", "error")
        finally:
            con.close()
    return render_template("register.html")

@app.route("/dashboard")
@login_required()
def dashboard():
    con = db()
    counts = {
        "mahasiswa": con.execute("SELECT COUNT(*) FROM mahasiswa").fetchone()[0],
        "dosen": con.execute("SELECT COUNT(*) FROM dosen").fetchone()[0],
        "matakuliah": con.execute("SELECT COUNT(*) FROM matakuliah").fetchone()[0],
        "jadwal": con.execute("SELECT COUNT(*) FROM jadwal").fetchone()[0],
    }
    jadwal = con.execute("""SELECT j.*, m.nama AS mk, d.nama AS dosen
        FROM jadwal j JOIN matakuliah m ON m.id=j.matakuliah_id
        JOIN dosen d ON d.id=j.dosen_id ORDER BY j.id DESC LIMIT 5""").fetchall()
    con.close()
    return render_template("dashboard.html", counts=counts, jadwal=jadwal)

@app.route("/mahasiswa", methods=["GET", "POST"])
@login_required("admin")
def mahasiswa():
    con = db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "delete":
            con.execute("DELETE FROM mahasiswa WHERE id=?", (request.form["id"],))
        elif action == "save":
            data = (request.form["nim"], request.form["nama"], request.form.get("jk"),
                    request.form.get("alamat"), request.form.get("prodi"),
                    request.form.get("email"), request.form.get("no_hp"))
            if request.form.get("id"):
                con.execute("""UPDATE mahasiswa SET nim=?,nama=?,jk=?,alamat=?,prodi=?,email=?,no_hp=? WHERE id=?""",
                            data + (request.form["id"],))
            else:
                con.execute("""INSERT INTO mahasiswa(nim,nama,jk,alamat,prodi,email,no_hp)
                               VALUES(?,?,?,?,?,?,?)""", data)
        con.commit()
        con.close()
        flash("Data mahasiswa berhasil diproses.", "success")
        return redirect(url_for("mahasiswa"))
    edit = con.execute("SELECT * FROM mahasiswa WHERE id=?", (request.args.get("edit"),)).fetchone() if request.args.get("edit") else None
    rows = con.execute("SELECT * FROM mahasiswa ORDER BY id DESC").fetchall()
    con.close()
    return render_template("mahasiswa.html", rows=rows, edit=edit)

@app.route("/dosen", methods=["GET", "POST"])
@login_required("admin")
def dosen():
    con = db()
    if request.method == "POST":
        if request.form.get("action") == "delete":
            con.execute("DELETE FROM dosen WHERE id=?", (request.form["id"],))
        else:
            data = (request.form["nidn"], request.form["nama"], request.form.get("alamat"),
                    request.form.get("email"), request.form.get("no_hp"))
            if request.form.get("id"):
                con.execute("UPDATE dosen SET nidn=?,nama=?,alamat=?,email=?,no_hp=? WHERE id=?", data+(request.form["id"],))
            else:
                con.execute("INSERT INTO dosen(nidn,nama,alamat,email,no_hp) VALUES(?,?,?,?,?)", data)
        con.commit(); con.close()
        flash("Data dosen berhasil diproses.", "success")
        return redirect(url_for("dosen"))
    edit = con.execute("SELECT * FROM dosen WHERE id=?", (request.args.get("edit"),)).fetchone() if request.args.get("edit") else None
    rows = con.execute("SELECT * FROM dosen ORDER BY id DESC").fetchall()
    con.close()
    return render_template("dosen.html", rows=rows, edit=edit)

@app.route("/matakuliah", methods=["GET", "POST"])
@login_required("admin")
def matakuliah():
    con = db()
    if request.method == "POST":
        if request.form.get("action") == "delete":
            con.execute("DELETE FROM matakuliah WHERE id=?", (request.form["id"],))
        else:
            data = (request.form["kode"], request.form["nama"], request.form["sks"], request.form["semester"])
            if request.form.get("id"):
                con.execute("UPDATE matakuliah SET kode=?,nama=?,sks=?,semester=? WHERE id=?", data+(request.form["id"],))
            else:
                con.execute("INSERT INTO matakuliah(kode,nama,sks,semester) VALUES(?,?,?,?)", data)
        con.commit(); con.close()
        flash("Data mata kuliah berhasil diproses.", "success")
        return redirect(url_for("matakuliah"))
    edit = con.execute("SELECT * FROM matakuliah WHERE id=?", (request.args.get("edit"),)).fetchone() if request.args.get("edit") else None
    rows = con.execute("SELECT * FROM matakuliah ORDER BY id DESC").fetchall()
    con.close()
    return render_template("matakuliah.html", rows=rows, edit=edit)

@app.route("/jadwal", methods=["GET", "POST"])
@login_required()
def jadwal():
    con = db()
    if request.method == "POST":
        if session["role"] != "admin":
            con.close(); flash("Hanya admin yang dapat mengubah jadwal.", "error")
            return redirect(url_for("jadwal"))
        if request.form.get("action") == "delete":
            con.execute("DELETE FROM jadwal WHERE id=?", (request.form["id"],))
        else:
            data = (request.form["matakuliah_id"], request.form["dosen_id"],
                    request.form["hari"], request.form["jam"], request.form["ruangan"])
            if request.form.get("id"):
                con.execute("UPDATE jadwal SET matakuliah_id=?,dosen_id=?,hari=?,jam=?,ruangan=? WHERE id=?", data+(request.form["id"],))
            else:
                con.execute("INSERT INTO jadwal(matakuliah_id,dosen_id,hari,jam,ruangan) VALUES(?,?,?,?,?)", data)
        con.commit(); con.close()
        flash("Jadwal berhasil diproses.", "success")
        return redirect(url_for("jadwal"))
    edit = con.execute("SELECT * FROM jadwal WHERE id=?", (request.args.get("edit"),)).fetchone() if request.args.get("edit") else None
    rows = con.execute("""SELECT j.*,m.nama AS mk,d.nama AS nama_dosen FROM jadwal j
        JOIN matakuliah m ON m.id=j.matakuliah_id JOIN dosen d ON d.id=j.dosen_id
        ORDER BY CASE j.hari WHEN 'Senin' THEN 1 WHEN 'Selasa' THEN 2 WHEN 'Rabu' THEN 3 WHEN 'Kamis' THEN 4 WHEN 'Jumat' THEN 5 WHEN 'Sabtu' THEN 6 ELSE 7 END,j.jam""").fetchall()
    mks = con.execute("SELECT * FROM matakuliah ORDER BY nama").fetchall()
    dosens = con.execute("SELECT * FROM dosen ORDER BY nama").fetchall()
    con.close()
    return render_template("jadwal.html", rows=rows, mks=mks, dosens=dosens, edit=edit)

@app.route("/nilai", methods=["GET", "POST"])
@login_required()
def nilai():
    con = db()
    if request.method == "POST":
        if session["role"] != "admin":
            con.close(); flash("Hanya admin yang dapat mengubah nilai.", "error")
            return redirect(url_for("nilai"))
        if request.form.get("action") == "delete":
            con.execute("DELETE FROM nilai WHERE id=?", (request.form["id"],))
        else:
            data = (request.form["mahasiswa_id"], request.form["matakuliah_id"], request.form["nilai"])
            if request.form.get("id"):
                con.execute("UPDATE nilai SET mahasiswa_id=?,matakuliah_id=?,nilai=? WHERE id=?", data+(request.form["id"],))
            else:
                con.execute("INSERT INTO nilai(mahasiswa_id,matakuliah_id,nilai) VALUES(?,?,?)", data)
        con.commit(); con.close()
        flash("Nilai berhasil diproses.", "success")
        return redirect(url_for("nilai"))
    if session["role"] == "admin":
        rows = con.execute("""SELECT n.*,m.nama AS mahasiswa,m.nim,k.nama AS mk FROM nilai n
          JOIN mahasiswa m ON m.id=n.mahasiswa_id JOIN matakuliah k ON k.id=n.matakuliah_id ORDER BY m.nama""").fetchall()
    else:
        rows = con.execute("""SELECT n.*,m.nama AS mahasiswa,m.nim,k.nama AS mk FROM nilai n
          JOIN mahasiswa m ON m.id=n.mahasiswa_id JOIN matakuliah k ON k.id=n.matakuliah_id
          WHERE m.nim=? ORDER BY k.nama""", (session.get("nim"),)).fetchall()
    mhs = con.execute("SELECT * FROM mahasiswa ORDER BY nama").fetchall()
    mks = con.execute("SELECT * FROM matakuliah ORDER BY nama").fetchall()
    edit = con.execute("SELECT * FROM nilai WHERE id=?", (request.args.get("edit"),)).fetchone() if request.args.get("edit") and session["role"]=="admin" else None
    con.close()
    return render_template("nilai.html", rows=rows, mhs=mhs, mks=mks, edit=edit)

@app.route("/laporan")
@login_required("admin")
def laporan():
    con = db()
    rows = con.execute("""SELECT m.nim,m.nama,COUNT(n.id) AS jumlah_nilai
      FROM mahasiswa m LEFT JOIN nilai n ON n.mahasiswa_id=m.id
      GROUP BY m.id ORDER BY m.nama""").fetchall()
    con.close()
    return render_template("laporan.html", rows=rows)

@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
