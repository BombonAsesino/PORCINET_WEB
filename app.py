# app.py
from flask import Flask, render_template, request, redirect, url_for, flash, session
from werkzeug.security import generate_password_hash, check_password_hash
from config import Config
from extensions import db
from models import Usuario, Rol, Animal, RegistroSalud, Alimentacion, Alerta, Inventario
from functools import wraps
from sqlalchemy import func

from datetime import datetime
import re

app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)

# --------- Bootstrap mínimo de datos (roles) ----------
with app.app_context():
    db.create_all()
    if not Rol.query.first():
        db.session.add_all([
            Rol(nombre="Administrador", descripcion="Gestión completa"),
            Rol(nombre="Productor", descripcion="Operación diaria"),
        ])
        db.session.commit()

# ---------------------- Helpers -----------------------
def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("usuario_id"):
            return redirect(url_for("login"))
        return fn(*args, **kwargs)
    return wrapper

def productor_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("usuario_id"):
            return redirect(url_for("login"))
        if session.get("rol") != "productor":
            return redirect(url_for("admin_home"))
        return fn(*args, **kwargs)
    return wrapper

# NUEVO: protector para vistas de administrador
def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not session.get("usuario_id"):
            return redirect(url_for("login"))
        if session.get("rol") != "admin":
            return redirect(url_for("producer_home"))
        return fn(*args, **kwargs)
    return wrapper

# ----------------- Rutas públicas ---------------------
@app.get("/")
def landing():
    return render_template("public/index.html")

# ----------------- Registro ---------------------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        contrasena = request.form.get("contrasena", "")

        if not nombre or not correo or not contrasena:
            flash("Todos los campos son obligatorios", "danger")
        elif not re.match(r"[^@]+@[^@]+\.[^@]+", correo):
            flash("Formato de correo no válido", "warning")
        elif len(contrasena) < 6:
            flash("La contraseña debe tener al menos 6 caracteres", "warning")
        elif Usuario.query.filter_by(correo=correo).first():
            flash("El correo ya está registrado", "warning")
        else:
            rol_prod = Rol.query.filter_by(nombre="Productor").first()
            user = Usuario(
                nombre=nombre,
                correo=correo,
                contrasena=generate_password_hash(contrasena),
                rol_id=rol_prod.id if rol_prod else 2,
            )
            db.session.add(user)
            db.session.commit()
            flash("Usuario registrado correctamente. Inicia sesión.", "success")
            return redirect(url_for("login"))

    return render_template("auth/register.html")

# ----------------- Login ------------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        correo = request.form.get("correo", "").strip().lower()
        contrasena = request.form.get("contrasena", "")

        if not correo or not contrasena:
            flash("Todos los campos son obligatorios", "danger")
        elif not re.match(r"[^@]+@[^@]+\.[^@]+", correo):
            flash("Formato de correo no válido", "warning")
        elif len(contrasena) < 6:
            flash("La contraseña debe tener al menos 6 caracteres", "warning")
        else:
            usuario = Usuario.query.filter_by(correo=correo).first()
            if usuario and check_password_hash(usuario.contrasena, contrasena):
                session.clear()
                session["usuario_id"] = usuario.id
                session["nombre"] = usuario.nombre

                # NUEVO: admin por rol o por correo maestro
                is_admin = (usuario.rol_id == 1) or (usuario.correo.lower() == "master2002@gmail.com")
                session["rol"] = "admin" if is_admin else "productor"

                flash("Inicio de sesión exitoso", "success")
                return redirect(url_for("admin_home" if session["rol"] == "admin" else "producer_home"))
            flash("Credenciales incorrectas", "danger")

    return render_template("auth/login.html")

# ----------------- Paneles por rol --------------------
@app.get("/admin")
@login_required
@admin_required
def admin_home():
    # KPIs globales
    total_usuarios = Usuario.query.count()
    total_animales = Animal.query.count()
    total_alertas  = Alerta.query.filter_by(estado="pendiente").count()
    total_insumos  = Inventario.query.count()

    # Actividad (ejemplo simple con alertas recientes)
    actividad = Alerta.query.order_by(Alerta.cuando.desc()).limit(10).all()
    actividad_rows = [{
        "fecha": a.cuando.strftime("%Y-%m-%d %H:%M") if isinstance(a.cuando, datetime) else str(a.cuando),
        "accion": f"Alerta {a.estado}",
        "usuario": a.usuario_id,
        "detalle": a.titulo
    } for a in actividad]

    return render_template(
        "admin/dashboard.html",
        nombre=session.get("nombre"),
        total_usuarios=total_usuarios,
        total_animales=total_animales,
        total_alertas=total_alertas,
        total_insumos=total_insumos,
        actividad=actividad_rows
    )

@app.get("/producer")
@login_required
def producer_home():
    has_animals = Animal.query.filter_by(usuario_id=session["usuario_id"]).first() is not None
    return render_template("producer/dashboard.html", nombre=session.get("nombre"), has_animals=has_animals)

# -------- ADMIN: Listados globales --------------------
@app.get("/admin/users")
@login_required
@admin_required
def admin_users():
    usuarios = Usuario.query.order_by(Usuario.id.asc()).all()
    return render_template("admin/users_list.html", usuarios=usuarios)

@app.get("/admin/animals")
@login_required
@admin_required
def admin_animals():
    animales = Animal.query.order_by(Animal.codigo_animal.asc()).all()
    return render_template("admin/animals_list.html", animales=animales)

@app.get("/admin/alerts")
@login_required
@admin_required
def admin_alerts():
    ahora = datetime.now()
    proximas = Alerta.query.filter(Alerta.estado == "pendiente", Alerta.cuando >= ahora).order_by(Alerta.cuando.asc()).all()
    vencidas = Alerta.query.filter(Alerta.estado == "pendiente", Alerta.cuando <  ahora).order_by(Alerta.cuando.asc()).all()
    hechas   = Alerta.query.filter(Alerta.estado == "hecho").order_by(Alerta.cuando.desc()).all()
    return render_template("admin/alerts_list.html", proximas=proximas, vencidas=vencidas, hechas=hechas)

# -------- ADMIN: Inventario (LISTA) -------------------
@app.get("/admin/inventory")
@login_required
@admin_required
def admin_inventory():
    # Como admin puedes listar todos los productos (global). Si prefieres ver solo los tuyos, filtra por usuario_id=session["usuario_id"]
    productos = Inventario.query.order_by(Inventario.nombre_insumo.asc()).all()
    return render_template("admin/inventory_list.html", productos=productos)

# -------- ADMIN: Inventario (NUEVO) -------------------
@app.route("/admin/inventory/new", methods=["GET", "POST"])
@login_required
@admin_required
def admin_inventory_new():
    categorias = ["Alimento", "Medicamento", "Herramienta", "Otro"]
    unidades = ["kg", "lt", "unid"]

    if request.method == "POST":
        nombre = request.form.get("nombre_insumo", "").strip()
        cantidad = request.form.get("cantidad", "").strip()

        # HU06: validar nombre no vacío y cantidad numérica positiva
        if not nombre:
            flash("El nombre no puede estar vacío.", "warning")
        elif not cantidad or not es_numero_pos(cantidad):
            flash("La cantidad debe ser numérica positiva.", "warning")
        else:
            categoria = request.form.get("categoria", "").strip()
            unidad = request.form.get("unidad", "").strip()
            costo = request.form.get("costo_unitario", "").strip()

            if costo and (not es_numero_pos(costo) and not es_cero(costo)):
                flash("El costo unitario debe ser un número positivo (o 0).", "warning")
                return render_template("admin/inventory_form.html",
                                       item=None, categorias=categorias, unidades=unidades)

            item = Inventario(
                # Si quieres que los cree “el admin actual” como dueño:
                usuario_id=session["usuario_id"],
                nombre_insumo=nombre,
                categoria=categoria or None,
                cantidad=float(cantidad),
                unidad=unidad or None,
                costo_unitario=float(costo) if costo else 0
            )
            db.session.add(item)
            db.session.commit()
            flash("Producto agregado al inventario.", "success")
            return redirect(url_for("admin_inventory"))

    return render_template("admin/inventory_form.html", item=None,
                           categorias=categorias, unidades=unidades)

# -------- ADMIN: Inventario (EDITAR) ------------------
@app.route("/admin/inventory/<int:item_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def admin_inventory_edit(item_id):
    categorias = ["Alimento", "Medicamento", "Herramienta", "Otro"]
    unidades = ["kg", "lt", "unid"]

    # Si quieres restringir a “solo lo que creó el admin”, añade filter_by(usuario_id=session["usuario_id"])
    item = Inventario.query.filter_by(id=item_id).first()
    if not item:
        flash("Producto no encontrado.", "warning")
        return redirect(url_for("admin_inventory"))

    if request.method == "POST":
        nombre = request.form.get("nombre_insumo", "").strip()
        cantidad = request.form.get("cantidad", "").strip()

        if not nombre:
            flash("El nombre no puede estar vacío.", "warning")
        elif not cantidad or not es_numero_pos(cantidad):
            flash("La cantidad debe ser numérica positiva.", "warning")
        else:
            categoria = request.form.get("categoria", "").strip()
            unidad = request.form.get("unidad", "").strip()
            costo = request.form.get("costo_unitario", "").strip()

            if costo and (not es_numero_pos(costo) and not es_cero(costo)):
                flash("El costo unitario debe ser un número positivo (o 0).", "warning")
                return render_template("admin/inventory_form.html",
                                       item=item, categorias=categorias, unidades=unidades)

            item.nombre_insumo = nombre
            item.cantidad = float(cantidad)
            item.categoria = categoria or None
            item.unidad = unidad or None
            item.costo_unitario = float(costo) if costo else 0

            db.session.commit()
            flash("Producto actualizado.", "success")
            return redirect(url_for("admin_inventory"))

    return render_template("admin/inventory_form.html",
                           item=item, categorias=categorias, unidades=unidades)

# -------- ADMIN: Inventario (BORRAR) ------------------
@app.post("/admin/inventory/<int:item_id>/delete")
@login_required
@admin_required
def admin_inventory_delete(item_id):
    # Si quieres restringir por dueño, añade usuario_id=session["usuario_id"]
    item = Inventario.query.filter_by(id=item_id).first()
    if not item:
        flash("Producto no encontrado.", "warning")
    else:
        db.session.delete(item)
        db.session.commit()
        flash("Producto eliminado.", "info")
    return redirect(url_for("admin_inventory"))

# ----------------- CRUD: Animales (productor) ---------
@app.get("/producer/animals")
@productor_required
def animals_list():
    uid = session["usuario_id"]
    animales = Animal.query.filter_by(usuario_id=uid).order_by(Animal.codigo_animal).all()
    return render_template("producer/animals_list.html", animales=animales)

@app.route("/producer/animals/new", methods=["GET", "POST"])
@productor_required
def animal_new():
    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip()
        nombre = request.form.get("nombre", "").strip()
        if not codigo:
            flash("El código/arete del animal es obligatorio.", "danger")
        elif Animal.query.filter_by(codigo_animal=codigo).first():
            flash("Ya existe un animal con ese código.", "warning")
        else:
            db.session.add(Animal(codigo_animal=codigo, nombre=nombre or None, usuario_id=session["usuario_id"]))
            db.session.commit()
            flash("Animal creado.", "success")
            return redirect(url_for("animals_list"))
    return render_template("producer/animal_form.html", animal=None)

@app.route("/producer/animals/<int:animal_id>/edit", methods=["GET", "POST"])
@productor_required
def animal_edit(animal_id):
    uid = session["usuario_id"]
    animal = Animal.query.filter_by(id=animal_id, usuario_id=uid).first()
    if not animal:
        flash("Animal no encontrado.", "warning")
        return redirect(url_for("animals_list"))

    if request.method == "POST":
        codigo = request.form.get("codigo", "").strip()
        nombre = request.form.get("nombre", "").strip()
        if not codigo:
            flash("El código/arete es obligatorio.", "danger")
        elif Animal.query.filter(Animal.id != animal.id, Animal.codigo_animal == codigo).first():
            flash("Ya existe otro animal con ese código.", "warning")
        else:
            animal.codigo_animal = codigo
            animal.nombre = nombre or None
            db.session.commit()
            flash("Animal actualizado.", "success")
            return redirect(url_for("animals_list"))

    return render_template("producer/animal_form.html", animal=animal)

@app.post("/producer/animals/<int:animal_id>/delete")
@productor_required
def animal_delete(animal_id):
    uid = session["usuario_id"]
    animal = Animal.query.filter_by(id=animal_id, usuario_id=uid).first()
    if not animal:
        flash("Animal no encontrado.", "warning")
    else:
        db.session.delete(animal)
        db.session.commit()
        flash("Animal eliminado.", "info")
    return redirect(url_for("animals_list"))

# -------- ADMIN: Editar y borrar usuario --------------
@app.route("/admin/users/<int:user_id>/edit", methods=["GET", "POST"])
@login_required
@admin_required
def admin_user_edit(user_id):
    user = Usuario.query.get_or_404(user_id)
    roles = Rol.query.order_by(Rol.id.asc()).all()

    if request.method == "POST":
        nombre = request.form.get("nombre", "").strip()
        correo = request.form.get("correo", "").strip().lower()
        rol_id = request.form.get("rol_id", "").strip()
        nueva_pass = request.form.get("nueva_pass", "").strip()

        # Validaciones
        if not nombre or not correo or not rol_id:
            flash("Nombre, correo y rol son obligatorios.", "danger")
            return render_template("admin/user_form.html", user=user, roles=roles)

        if not re.match(r"[^@]+@[^@]+\.[^@]+", correo):
            flash("Formato de correo no válido.", "warning")
            return render_template("admin/user_form.html", user=user, roles=roles)

        # correo único (excluyendo al propio usuario)
        if Usuario.query.filter(Usuario.id != user.id, Usuario.correo == correo).first():
            flash("Ese correo ya está registrado en otro usuario.", "warning")
            return render_template("admin/user_form.html", user=user, roles=roles)

        # Si se intenta bajar al último admin: bloquear
        if int(rol_id) != 1 and user.rol_id == 1:
            admins = Usuario.query.filter_by(rol_id=1).count()
            if admins == 1:
                flash("No puedes quitar el rol de Administrador al último admin.", "warning")
                return render_template("admin/user_form.html", user=user, roles=roles)

        # Actualizar campos
        user.nombre = nombre
        user.correo = correo
        user.rol_id = int(rol_id)

        # Contraseña opcional
        if nueva_pass:
            if len(nueva_pass) < 6:
                flash("La nueva contraseña debe tener al menos 6 caracteres.", "warning")
                return render_template("admin/user_form.html", user=user, roles=roles)
            user.contrasena = generate_password_hash(nueva_pass)

        db.session.commit()
        flash("Usuario actualizado correctamente.", "success")
        return redirect(url_for("admin_users"))

    return render_template("admin/user_form.html", user=user, roles=roles)

@app.post("/admin/users/<int:user_id>/delete")
@login_required
@admin_required
def admin_user_delete(user_id):
    user = Usuario.query.get_or_404(user_id)

    # No borrarse a sí mismo
    if user.id == session.get("usuario_id"):
        flash("No puedes borrar tu propio usuario.", "warning")
        return redirect(url_for("admin_users"))

    # No borrar al último admin
    if user.rol_id == 1:
        admins = Usuario.query.filter_by(rol_id=1).count()
        if admins == 1:
            flash("No puedes borrar al último Administrador.", "warning")
            return redirect(url_for("admin_users"))

    db.session.delete(user)
    db.session.commit()
    flash("Usuario eliminado.", "info")
    return redirect(url_for("admin_users"))

# ----------------- HU03: Salud animal -----------------
@app.get("/producer/health")
@productor_required
def health_list():
    uid = session["usuario_id"]
    registros = (
        db.session.query(RegistroSalud, Animal)
        .join(Animal, RegistroSalud.animal_id == Animal.id)
        .filter(Animal.usuario_id == uid)
        .order_by(RegistroSalud.fecha.desc())
        .all()
    )
    return render_template("producer/health_list.html", registros=registros)

@app.route("/producer/health/new", methods=["GET", "POST"])
@productor_required
def health_new():
    uid = session["usuario_id"]
    animales = Animal.query.filter_by(usuario_id=uid).order_by(Animal.codigo_animal).all()

    if request.method == "POST":
        animal_id = request.form.get("animal_id", "").strip()
        tipo = request.form.get("tipo", "").strip()
        fecha_str = request.form.get("fecha", "").strip()
        notas = request.form.get("notas", "").strip()

        if not animal_id or not tipo or not fecha_str:
            flash("Animal, tipo de tratamiento y fecha son obligatorios.", "danger")
        else:
            animal = Animal.query.filter_by(id=animal_id, usuario_id=uid).first()
            if not animal:
                flash("El animal seleccionado no existe o no te pertenece.", "warning")
            else:
                try:
                    fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
                    db.session.add(RegistroSalud(
                        animal_id=animal.id,
                        fecha=fecha,
                        tratamiento=tipo,
                        descripcion=notas or None,
                    ))
                    db.session.commit()
                    flash("Registro de salud guardado.", "success")
                    return redirect(url_for("health_list"))
                except ValueError:
                    flash("Fecha inválida.", "warning")

    return render_template("producer/health_form.html", animales=animales)

# ----------------- HU04: Alimentación -----------------
@app.get("/producer/feed")
@productor_required
def feed_list():
    uid = session["usuario_id"]
    filas = (
        db.session.query(Alimentacion, Animal)
        .join(Animal, Alimentacion.animal_id == Animal.id)
        .filter(Animal.usuario_id == uid)
        .order_by(Alimentacion.fecha.desc())
        .all()
    )
    return render_template("producer/feed_list.html", filas=filas)

@app.route("/producer/feed/new", methods=["GET", "POST"])
@productor_required
def feed_new():
    uid = session["usuario_id"]
    animales = Animal.query.filter_by(usuario_id=uid).order_by(Animal.codigo_animal).all()
    categorias = ["Concentrado", "Maíz", "Suero", "Forraje", "Otro"]

    if request.method == "POST":
        animal_id = request.form.get("animal_id", "").strip()
        fecha_str = request.form.get("fecha", "").strip()
        categoria = request.form.get("categoria", "").strip()
        cantidad = request.form.get("cantidad", "").strip()
        costo = request.form.get("costo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()

        # Validaciones HU04: categoría seleccionada y monto positivo
        if not animal_id or not fecha_str or not categoria or not costo:
            flash("Animal, fecha, categoría y costo son obligatorios.", "danger")
        else:
            try:
                monto = float(costo)
                if monto <= 0:
                    raise ValueError("monto no positivo")
            except Exception:
                flash("El costo debe ser un número positivo.", "warning")
                return render_template("producer/feed_form.html", animales=animales, categorias=categorias)

            animal = Animal.query.filter_by(id=animal_id, usuario_id=uid).first()
            if not animal:
                flash("El animal seleccionado no existe o no te pertenece.", "warning")
            else:
                try:
                    fecha = datetime.strptime(fecha_str, "%Y-%m-%d").date()
                except ValueError:
                    flash("Fecha inválida.", "warning")
                    return render_template("producer/feed_form.html", animales=animales, categorias=categorias)

                cant = float(cantidad) if cantidad else None
                db.session.add(Alimentacion(
                    animal_id=animal.id,
                    fecha=fecha,
                    categoria=categoria,
                    cantidad=cant,
                    costo=monto,
                    descripcion=descripcion or None,
                ))
                db.session.commit()
                flash("Gasto de alimentación registrado.", "success")
                return redirect(url_for("feed_list"))

    return render_template("producer/feed_form.html", animales=animales, categorias=categorias)

# ----------------- HU05: Alertas -----------------
@app.get("/producer/alerts")
@productor_required
def alert_list():
    uid = session["usuario_id"]
    ahora = datetime.now()
    alertas = (Alerta.query
               .filter_by(usuario_id=uid)
               .order_by(Alerta.cuando.asc())
               .all())
    proximas = [a for a in alertas if a.estado == "pendiente" and a.cuando >= ahora]
    vencidas = [a for a in alertas if a.estado == "pendiente" and a.cuando <  ahora]
    hechas   = [a for a in alertas if a.estado == "hecho"]
    return render_template("producer/alert_list.html",
                           proximas=proximas, vencidas=vencidas, hechas=hechas)

@app.route("/producer/alerts/new", methods=["GET", "POST"])
@productor_required
def alert_new():
    if request.method == "POST":
        titulo = request.form.get("titulo", "").strip()
        fecha  = request.form.get("fecha", "").strip()
        hora   = request.form.get("hora", "").strip()
        desc   = request.form.get("descripcion", "").strip()

        # Corregido: sin coma
        if not titulo or not fecha or not hora:
            flash("Título, fecha y hora son obligatorios.", "danger")
        else:
            try:
                cuando = datetime.strptime(f"{fecha} {hora}", "%Y-%m-%d %H:%M")
                db.session.add(Alerta(
                    usuario_id=session["usuario_id"],
                    titulo=titulo,
                    descripcion=desc or None,
                    cuando=cuando
                ))
                db.session.commit()
                flash("Alerta creada.", "success")
                return redirect(url_for("alert_list"))
            except ValueError:
                flash("Fecha u hora inválida.", "warning")

    return render_template("producer/alert_form.html")

@app.post("/producer/alerts/<int:alerta_id>/done")
@productor_required
def alert_done(alerta_id):
    a = Alerta.query.filter_by(id=alerta_id, usuario_id=session["usuario_id"]).first()
    if not a:
        flash("Alerta no encontrada.", "warning")
    else:
        a.estado = "hecho"
        db.session.commit()
        flash("Alerta marcada como realizada.", "info")
    return redirect(url_for("alert_list"))

@app.post("/producer/alerts/<int:alerta_id>/delete")
@productor_required
def alert_delete(alerta_id):
    a = Alerta.query.filter_by(id=alerta_id, usuario_id=session["usuario_id"]).first()
    if not a:
        flash("Alerta no encontrada.", "warning")
    else:
        db.session.delete(a)
        db.session.commit()
        flash("Alerta eliminada.", "info")
    return redirect(url_for("alert_list"))

# ----------------- Inventario: listado y alta (productor) -----------------
@app.get("/producer/inventory")
@productor_required
def inventory_list():
    uid = session["usuario_id"]
    productos = Inventario.query.filter_by(usuario_id=uid).order_by(Inventario.nombre_insumo).all()
    return render_template("producer/inventory_list.html", productos=productos)

@app.route("/producer/inventory/new", methods=["GET", "POST"])
@productor_required
def inventory_new():
    if request.method == "POST":
        nombre = request.form.get("nombre_insumo", "").strip()
        categoria = request.form.get("categoria", "").strip()
        cantidad = request.form.get("cantidad", "").strip()
        unidad = request.form.get("unidad", "").strip()
        costo = request.form.get("costo_unitario", "").strip()

        # Validaciones HU06
        if not nombre:
            flash("El nombre no puede estar vacío.", "warning")
        elif not cantidad or not es_numero_pos(cantidad):
            flash("La cantidad debe ser numérica positiva.", "warning")
        elif costo and (not es_numero_pos(costo) and not es_cero(costo)):
            flash("El costo unitario debe ser un número positivo (o 0).", "warning")
        else:
            item = Inventario(
                usuario_id=session["usuario_id"],
                nombre_insumo=nombre,
                categoria=categoria or None,
                cantidad=float(cantidad),
                unidad=unidad or None,
                costo_unitario=float(costo) if costo else 0
            )
            db.session.add(item)
            db.session.commit()
            flash("Producto agregado al inventario.", "success")
            return redirect(url_for("inventory_list"))

    categorias = ["Alimento", "Medicamento", "Herramienta", "Otro"]
    unidades = ["kg", "lt", "unid"]
    return render_template("producer/inventory_form.html", categorias=categorias, unidades=unidades)

# helpers locales
def es_numero_pos(x: str) -> bool:
    try:
        return float(x) > 0
    except:
        return False

def es_cero(x: str) -> bool:
    try:
        return float(x) == 0
    except:
        return False
    

    # ================== ADMIN: REPORTES (HU08) ==================

@app.get("/admin/reports")
@login_required
@admin_required
def admin_reports_home():
    # números rápidos para la tarjeta de resumen
    total_productores = Usuario.query.join(Rol, Usuario.rol_id == Rol.id)\
                         .filter(Rol.nombre == "Productor").count()
    total_items_inv   = Inventario.query.count()
    return render_template("admin/reports_home.html",
                           total_productores=total_productores,
                           total_items_inv=total_items_inv)

# ---------- Reporte: PRODUCTORES (HTML) ----------
@app.get("/admin/reports/producers")
@login_required
@admin_required
def admin_report_producers():
    rol_prod = Rol.query.filter_by(nombre="Productor").first()
    productores = Usuario.query.filter_by(rol_id=rol_prod.id).order_by(Usuario.id.asc()).all() if rol_prod else []

    if not productores:
        flash("No hay productores para generar el reporte.", "warning")
        return redirect(url_for("admin_reports_home"))

    # armar filas con métricas simples
    filas = []
    for u in productores:
        filas.append({
            "id": u.id,
            "nombre": u.nombre,
            "correo": u.correo,
            "animales": Animal.query.filter_by(usuario_id=u.id).count(),
            "alertas_pend": Alerta.query.filter_by(usuario_id=u.id, estado="pendiente").count(),
            "items_inv": Inventario.query.filter_by(usuario_id=u.id).count(),
        })
    return render_template("admin/report_producers.html", filas=filas)

# ---------- Reporte: PRODUCTORES (CSV) ----------
@app.get("/admin/reports/producers.csv")
@login_required
@admin_required
def admin_report_producers_csv():
    rol_prod = Rol.query.filter_by(nombre="Productor").first()
    productores = Usuario.query.filter_by(rol_id=rol_prod.id).order_by(Usuario.id.asc()).all() if rol_prod else []
    if not productores:
        flash("No hay productores para descargar.", "warning")
        return redirect(url_for("admin_reports_home"))

    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["ID","Nombre","Correo","Animales","Alertas pend.","Items inventario"])
    for u in productores:
        w.writerow([
            u.id, u.nombre, u.correo,
            Animal.query.filter_by(usuario_id=u.id).count(),
            Alerta.query.filter_by(usuario_id=u.id, estado="pendiente").count(),
            Inventario.query.filter_by(usuario_id=u.id).count()
        ])
    from flask import Response
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition":"attachment; filename=productores.csv"}
    )

# ---------- Reporte: INVENTARIO (HTML) ----------
@app.get("/admin/reports/inventory")
@login_required
@admin_required
def admin_report_inventory():
    # agregado por categoría (y cuenta de items)
    rows = (
        db.session.query(
            Inventario.categoria,
            func.count(Inventario.id).label("items"),
            func.coalesce(func.sum(Inventario.cantidad), 0).label("total_cantidad"),
            func.coalesce(func.sum(Inventario.cantidad * func.coalesce(Inventario.costo_unitario, 0)), 0).label("total_valor")
        )
        .group_by(Inventario.categoria)
        .order_by(Inventario.categoria.asc())
        .all()
    )

    if not rows:
        flash("No hay productos en inventario para generar el reporte.", "warning")
        return redirect(url_for("admin_reports_home"))

    # normalizar None -> 'Sin categoría'
    filas = []
    for r in rows:
        filas.append({
            "categoria": r.categoria or "Sin categoría",
            "items": int(r.items or 0),
            "total_cantidad": float(r.total_cantidad or 0),
            "total_valor": float(r.total_valor or 0),
        })
    return render_template("admin/report_inventory.html", filas=filas)

# ---------- Reporte: INVENTARIO (CSV) ----------
@app.get("/admin/reports/inventory.csv")
@login_required
@admin_required
def admin_report_inventory_csv():
    rows = (
        db.session.query(
            Inventario.categoria,
            func.count(Inventario.id).label("items"),
            func.coalesce(func.sum(Inventario.cantidad), 0).label("total_cantidad"),
            func.coalesce(func.sum(Inventario.cantidad * func.coalesce(Inventario.costo_unitario, 0)), 0).label("total_valor")
        )
        .group_by(Inventario.categoria)
        .order_by(Inventario.categoria.asc())
        .all()
    )
    if not rows:
        flash("No hay productos en inventario para descargar.", "warning")
        return redirect(url_for("admin_reports_home"))

    import csv, io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Categoría","Items","Total cantidad","Total valor"])
    for r in rows:
        w.writerow([
            r.categoria or "Sin categoría",
            int(r.items or 0),
            f"{float(r.total_cantidad or 0):.2f}",
            f"{float(r.total_valor or 0):.2f}",
        ])
    from flask import Response
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition":"attachment; filename=reporte_inventario.csv"}
    )


# ----------------- Logout -----------------------------
@app.get("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada", "info")
    return redirect(url_for("landing"))

# ----------------- Main -------------------------------
if __name__ == "__main__":
    app.run(debug=True)
