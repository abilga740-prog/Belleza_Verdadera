from flask import Flask, render_template, request, redirect, url_for, flash, session
import sqlite3
import secrets
import re
from datetime import datetime

from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

# Clave para mantener las sesiones durante los reinicios
app.secret_key = "belleza_verdadera_clave_local_2026"
# ==========================================
# CONEXIÓN CON MONGODB
# ==========================================

cliente_mongo = MongoClient("mongodb://127.0.0.1:27017/")

base_mongo = cliente_mongo["belleza_verdadera"]

coleccion_productos = base_mongo["productos"]
coleccion_categorias = base_mongo["categorias"]
coleccion_ventas = base_mongo["ventas"]
coleccion_detalles = base_mongo["detalle_venta"]

# ==========================================
# GENERAR IDENTIFICADORES NUMÉRICOS
# ==========================================

def siguiente_id(coleccion):

    ultimo = coleccion.find_one(
        sort=[("id", -1)]
    )

    if ultimo is None:
        return 1

    return ultimo["id"] + 1


# ==========================================
# CONEXIÓN CON LA BASE DE DATOS
# ==========================================

def conectar():
    conexion = sqlite3.connect("database.db")
    conexion.row_factory = sqlite3.Row
    return conexion


# ==========================================
# CREAR TABLAS
# ==========================================

def crear_base_datos():

    conexion = conectar()

    # Tabla de usuarios
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            usuario TEXT UNIQUE NOT NULL,
            contrasena TEXT NOT NULL,
            rol TEXT NOT NULL
        )
    """)

    # Tabla de mensajes de contacto
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS mensajes_contacto (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            nombre TEXT NOT NULL,
            correo TEXT NOT NULL,
            telefono TEXT NOT NULL,
            asunto TEXT NOT NULL,
            mensaje TEXT NOT NULL,
            fecha TEXT NOT NULL,
            FOREIGN KEY (cliente_id) REFERENCES usuarios(id)
        )
    """)

    # Tabla de productos
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS productos (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT NOT NULL,
            descripcion TEXT,
            precio REAL NOT NULL,
            categoria TEXT NOT NULL,
            imagen TEXT,
            stock INTEGER DEFAULT 0
        )
    """)

    # Tabla de categorías
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS categorias (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nombre TEXT UNIQUE NOT NULL
        )
    """)

    # Categorías iniciales
    categorias_iniciales = [
        ("Maquillaje",),
        ("Cuidado facial",),
        ("Uñas",),
        ("Accesorios",)
    ]

    conexion.executemany("""
        INSERT OR IGNORE INTO categorias (nombre)
        VALUES (?)
    """, categorias_iniciales)

    # Tabla de ventas
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS ventas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            cliente_id INTEGER NOT NULL,
            total REAL NOT NULL,
            fecha TEXT NOT NULL,
            estado TEXT DEFAULT 'Pendiente',
            FOREIGN KEY (cliente_id) REFERENCES usuarios(id)
        )
    """)

    # Detalle de ventas
    conexion.execute("""
        CREATE TABLE IF NOT EXISTS detalle_venta (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            venta_id INTEGER NOT NULL,
            producto_id INTEGER NOT NULL,
            cantidad INTEGER NOT NULL,
            precio REAL NOT NULL,
            FOREIGN KEY (venta_id) REFERENCES ventas(id),
            FOREIGN KEY (producto_id) REFERENCES productos(id)
        )
    """)

    # Crear administradora si no existe
    admin = conexion.execute(
        "SELECT id FROM usuarios WHERE usuario = ?",
        ("admin_belleza",)
    ).fetchone()

    if admin is None:

        contrasena_admin = "BellezaAdmin#2026"

        conexion.execute("""
            INSERT INTO usuarios
            (nombre, usuario, contrasena, rol)
            VALUES (?, ?, ?, ?)
        """, (
            "Administradora",
            "admin_belleza",
            generate_password_hash(contrasena_admin),
            "administradora"
        ))

        print("CUENTA DE ADMINISTRADORA CREADA")
        print("Usuario: admin_belleza")
        print("Contraseña: BellezaAdmin#2026")

    conexion.commit()
    conexion.close()

# ==========================================
# MIGRAR DATOS DE SQLITE A MONGODB
# ==========================================

def migrar_datos_mongodb():

    conexion = conectar()

    tablas = {
        "productos": coleccion_productos,
        "categorias": coleccion_categorias,
        "ventas": coleccion_ventas,
        "detalle_venta": coleccion_detalles
    }

    for tabla, coleccion in tablas.items():

        if coleccion.count_documents({}) == 0:

            registros = conexion.execute(
                f"SELECT * FROM {tabla}"
            ).fetchall()

            documentos = [dict(registro) for registro in registros]

            if documentos:
                coleccion.insert_many(documentos)

                print(
                    f"{len(documentos)} registros migrados: {tabla}"
                )

    conexion.close()

    print("Migración de datos finalizada.")

# ==========================================
# INICIO DE SESIÓN
# ==========================================

@app.route("/", methods=["GET", "POST"])
def login():

    if request.method == "POST":

        usuario = request.form.get("usuario", "").strip()
        contrasena = request.form.get("contrasena", "")

        conexion = conectar()

        cuenta = conexion.execute(
            "SELECT * FROM usuarios WHERE usuario = ?",
            (usuario,)
        ).fetchone()

        conexion.close()

        if cuenta and check_password_hash(cuenta["contrasena"], contrasena):

            session["usuario"] = cuenta["usuario"]
            session["rol"] = cuenta["rol"]
            session["nombre"] = cuenta["nombre"]

            return redirect(url_for("tienda"))

        flash("Usuario o contraseña incorrectos.")

    return render_template("login.html")


# ==========================================
# REGISTRO DE CLIENTES
# ==========================================

@app.route("/registro", methods=["GET", "POST"])
def registro():

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()

        if not nombre:
            flash("Escribe tu nombre.")
            return redirect(url_for("registro"))

        base = re.sub(r"[^a-z0-9]", "", nombre.lower())

        if not base:
            flash("Escribe un nombre válido.")
            return redirect(url_for("registro"))

        conexion = conectar()

        while True:

            usuario = base[:12] + str(secrets.randbelow(9000) + 1000)

            existe = conexion.execute(
                "SELECT id FROM usuarios WHERE usuario = ?",
                (usuario,)
            ).fetchone()

            if existe is None:
                break

        contrasena = secrets.token_urlsafe(9)

        conexion.execute("""
            INSERT INTO usuarios
            (nombre, usuario, contrasena, rol)
            VALUES (?, ?, ?, ?)
        """, (
            nombre,
            usuario,
            generate_password_hash(contrasena),
            "cliente"
        ))

        conexion.commit()
        conexion.close()

        flash(
            f"¡Cuenta creada! Usuario: {usuario} | "
            f"Contraseña: {contrasena}. Guarda estos datos."
        )

        return redirect(url_for("login"))

    return render_template("registro.html")

# ==========================================
# AGREGAR PRODUCTOS AL CARRITO CON MONGODB
# ==========================================

@app.route("/agregar-carrito/<int:id>", methods=["POST"])
def agregar_carrito(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    producto = coleccion_productos.find_one({"id": id})

    if producto is None:
        flash("El producto no existe.")
        return redirect(url_for("tienda"))

    carrito = session.get("carrito", {})
    cantidad_actual = carrito.get(str(id), 0)

    if cantidad_actual >= producto["stock"]:
        flash("No hay más unidades disponibles de este producto.")
        return redirect(url_for("tienda"))

    carrito[str(id)] = cantidad_actual + 1
    session["carrito"] = carrito

    flash("¡Producto agregado al carrito!")

    return redirect(url_for("tienda"))
# ==========================================
# MIS COMPRAS DEL CLIENTE
# ==========================================

@app.route("/mis-compras")
def mis_compras():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    conexion = conectar()

    cliente = conexion.execute(
        "SELECT id FROM usuarios WHERE usuario = ?",
        (session["usuario"],)
    ).fetchone()

    conexion.close()

    if cliente is None:
        flash("No se encontró tu cuenta.")
        return redirect(url_for("tienda"))

    ventas = list(
        coleccion_ventas.find({
            "cliente_id": cliente["id"]
        }).sort("id", -1)
    )

    return render_template("mis_compras.html", ventas=ventas)

# ==========================================
# CANCELAR PEDIDO DEL CLIENTE
# ==========================================

@app.route("/cancelar-pedido/<int:id>", methods=["POST"])
def cancelar_pedido(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    conexion = conectar()

    cliente = conexion.execute(
        "SELECT id FROM usuarios WHERE usuario = ?",
        (session["usuario"],)
    ).fetchone()

    conexion.close()

    if cliente is None:
        flash("No se encontró tu cuenta.")
        return redirect(url_for("tienda"))

    venta = coleccion_ventas.find_one({
        "id": id,
        "cliente_id": cliente["id"]
    })

    if venta is None:
        flash("No se encontró el pedido.")
        return redirect(url_for("mis_compras"))

    if venta["estado"] != "Pendiente":
        flash("Este pedido ya no se puede cancelar.")
        return redirect(url_for("mis_compras"))

    detalles = list(coleccion_detalles.find({"venta_id": id}))

    for detalle in detalles:
        coleccion_productos.update_one(
            {"id": detalle["producto_id"]},
            {"$inc": {"stock": detalle["cantidad"]}}
        )

    coleccion_ventas.update_one(
        {"id": id},
        {"$set": {"estado": "Cancelada"}}
    )

    flash("Pedido cancelado correctamente.")
    return redirect(url_for("mis_compras"))

# ==========================================
# VISUALIZAR CARRITO CON MONGODB
# ==========================================

@app.route("/carrito")
def ver_carrito():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    carrito = session.get("carrito", {})
    productos_carrito = []
    total = 0

    for id_producto, cantidad in carrito.items():

        producto = coleccion_productos.find_one({
            "id": int(id_producto)
        })

        if producto:

            subtotal = producto["precio"] * cantidad

            productos_carrito.append({
                "producto": producto,
                "cantidad": cantidad,
                "subtotal": subtotal
            })

            total += subtotal

    return render_template(
        "carrito.html",
        productos=productos_carrito,
        total=total
    )

# ==========================================
# FINALIZAR COMPRA CON MONGODB
# ==========================================

@app.route("/finalizar-compra", methods=["POST"])
def finalizar_compra():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "cliente":
        return redirect(url_for("administracion"))

    carrito = session.get("carrito", {})

    if not carrito:
        flash("Tu carrito está vacío.")
        return redirect(url_for("ver_carrito"))

    conexion = conectar()
    productos_actualizados = []
    venta_id = None

    try:

        cliente = conexion.execute(
            "SELECT id FROM usuarios WHERE usuario = ?",
            (session["usuario"],)
        ).fetchone()

        if cliente is None:
            raise ValueError("No se encontró el cliente.")

        total = 0
        detalles = []

        for id_producto, cantidad in carrito.items():

            producto = coleccion_productos.find_one({
                "id": int(id_producto)
            })

            if producto is None or cantidad <= 0:
                raise ValueError("Un producto ya no está disponible.")

            if producto["stock"] < cantidad:
                raise ValueError(
                    f"No hay existencias suficientes de {producto['nombre']}."
                )

            total += producto["precio"] * cantidad

            detalles.append({
                "producto_id": producto["id"],
                "cantidad": cantidad,
                "precio": producto["precio"]
            })

        # Descontar existencias de MongoDB
        for detalle in detalles:

            resultado = coleccion_productos.update_one(
                {
                    "id": detalle["producto_id"],
                    "stock": {"$gte": detalle["cantidad"]}
                },
                {
                    "$inc": {"stock": -detalle["cantidad"]}
                }
            )

            if resultado.modified_count == 0:
                raise ValueError(
                    "Las existencias cambiaron. Revisa tu carrito."
                )

            productos_actualizados.append(detalle)

        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        venta_id = siguiente_id(coleccion_ventas)

        coleccion_ventas.insert_one({
            "id": venta_id,
            "cliente_id": cliente["id"],
            "total": total,
            "fecha": fecha,
            "estado": "Pendiente"
        })

        for detalle in detalles:

            coleccion_detalles.insert_one({
                "id": siguiente_id(coleccion_detalles),
                "venta_id": venta_id,
                "producto_id": detalle["producto_id"],
                "cantidad": detalle["cantidad"],
                "precio": detalle["precio"]
            })

        session.pop("carrito", None)

        flash("¡Compra registrada correctamente!")

        return redirect(url_for("tienda"))

    except Exception as error:

        # Restaurar existencias si la compra falla
        for detalle in productos_actualizados:
            coleccion_productos.update_one(
                {"id": detalle["producto_id"]},
                {"$inc": {"stock": detalle["cantidad"]}}
            )

        if venta_id is not None:
            coleccion_ventas.delete_one({"id": venta_id})
            coleccion_detalles.delete_many({"venta_id": venta_id})

        flash(str(error))

        return redirect(url_for("ver_carrito"))

    finally:
        conexion.close()


# ==========================================
# TIENDA DEL CLIENTE CON MONGODB
# ==========================================

@app.route("/tienda")
def tienda():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] == "administradora":
        return redirect(url_for("administracion"))

    productos = list(
        coleccion_productos.find().sort("id", -1)
    )

    return render_template(
        "tienda.html",
        nombre=session["nombre"],
        rol=session["rol"],
        productos=productos
    )

# ==========================================
# PANEL DE ADMINISTRACIÓN
# ==========================================

@app.route("/administracion")
def administracion():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    return render_template(
        "administracion.html",
        nombre=session["nombre"]
    )


# ==========================================
# ADMINISTRAR CATEGORÍAS CON MONGODB
# ==========================================

@app.route("/categorias-admin", methods=["GET", "POST"])
def categorias_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()

        if not nombre:
            flash("Escribe el nombre de la categoría.")
            return redirect(url_for("categorias_admin"))

        if coleccion_categorias.find_one({"nombre": nombre}):
            flash("Esa categoría ya existe.")
            return redirect(url_for("categorias_admin"))

        coleccion_categorias.insert_one({
            "id": siguiente_id(coleccion_categorias),
            "nombre": nombre
        })

        flash("¡Categoría agregada correctamente!")
        return redirect(url_for("categorias_admin"))

    categorias = list(
        coleccion_categorias.find().sort("nombre", 1)
    )

    return render_template(
        "categorias.html",
        categorias=categorias
    )


# ==========================================
# ELIMINAR CATEGORÍAS CON MONGODB
# ==========================================

@app.route("/eliminar-categoria/<int:id>", methods=["POST"])
def eliminar_categoria(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    categoria = coleccion_categorias.find_one({"id": id})

    if categoria is None:
        flash("La categoría no existe.")
        return redirect(url_for("categorias_admin"))

    productos = coleccion_productos.find_one({
        "categoria": categoria["nombre"]
    })

    if productos:
        flash("No puedes eliminar una categoría que tiene productos.")
    else:
        coleccion_categorias.delete_one({"id": id})
        flash("Categoría eliminada correctamente.")

    return redirect(url_for("categorias_admin"))


# ==========================================
# ADMINISTRAR PRODUCTOS CON MONGODB
# ==========================================

@app.route("/productos-admin", methods=["GET", "POST"])
def productos_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        categoria = request.form.get("categoria", "").strip()

        try:

            precio = float(request.form.get("precio", 0))
            stock = int(request.form.get("stock", 0))

            if not nombre or not categoria or precio <= 0 or stock < 0:
                raise ValueError

            producto = {
                "id": siguiente_id(coleccion_productos),
                "nombre": nombre,
                "descripcion": descripcion,
                "precio": precio,
                "categoria": categoria,
                "imagen": "",
                "stock": stock
            }

            coleccion_productos.insert_one(producto)

            flash("¡Producto agregado correctamente!")

        except ValueError:
            flash("Revisa los datos y escribe un precio y stock válidos.")

        return redirect(url_for("productos_admin"))

    productos = list(
        coleccion_productos.find().sort("id", -1)
    )

    productos = list(
        coleccion_productos.find().sort("id", -1)
    )

    categorias = list(
        coleccion_categorias.find().sort("nombre", 1)
    )

    return render_template(
        "productos.html",
        productos=productos,
        categorias=categorias
    )

# ==========================================
# EDITAR PRODUCTOS CON MONGODB
# ==========================================

@app.route("/editar-producto/<int:id>", methods=["GET", "POST"])
def editar_producto(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    producto = coleccion_productos.find_one({"id": id})

    if producto is None:
        flash("El producto no existe.")
        return redirect(url_for("productos_admin"))

    if request.method == "POST":

        nombre = request.form.get("nombre", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        categoria = request.form.get("categoria", "").strip()

        try:
            precio = float(request.form.get("precio", 0))
            stock = int(request.form.get("stock", 0))

            if not nombre or not categoria or precio <= 0 or stock < 0:
                raise ValueError

            coleccion_productos.update_one(
                {"id": id},
                {"$set": {
                    "nombre": nombre,
                    "descripcion": descripcion,
                    "precio": precio,
                    "categoria": categoria,
                    "stock": stock
                }}
            )

            flash("¡Producto actualizado correctamente!")
            return redirect(url_for("productos_admin"))

        except ValueError:
            flash("Revisa los datos del producto.")

    categorias = list(
        coleccion_categorias.find().sort("nombre", 1)
    )

    return render_template(
        "editar_producto.html",
        producto=producto,
        categorias=categorias
    )


# ==========================================
# ELIMINAR PRODUCTOS CON MONGODB
# ==========================================

@app.route("/eliminar-producto/<int:id>", methods=["POST"])
def eliminar_producto(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para realizar esta acción.")
        return redirect(url_for("tienda"))

    resultado = coleccion_productos.delete_one({"id": id})

    if resultado.deleted_count > 0:
        flash("Producto eliminado correctamente.")
    else:
        flash("El producto no existe.")

    return redirect(url_for("productos_admin"))

# ==========================================
# CONSULTAR CLIENTES
# ==========================================

@app.route("/clientes-admin")
def clientes_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        flash("No tienes permiso para entrar aquí.")
        return redirect(url_for("tienda"))

    conexion = conectar()

    clientes = conexion.execute("""
        SELECT id, nombre, usuario, rol
        FROM usuarios
        WHERE rol = 'cliente'
        ORDER BY nombre
    """).fetchall()

    conexion.close()

    return render_template(
        "clientes.html",
        clientes=clientes
    )
# ==========================================
# CONSULTAR VENTAS
# ==========================================

@app.route("/ventas")
def ventas_admin():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        return redirect(url_for("tienda"))

    conexion = conectar()

    ventas_mongo = list(
        coleccion_ventas.find().sort("id", -1)
    )

    ventas = []

    for venta in ventas_mongo:

        cliente = conexion.execute(
            "SELECT nombre FROM usuarios WHERE id = ?",
            (venta["cliente_id"],)
        ).fetchone()

        ventas.append({
            "id": venta["id"],
            "cliente": cliente["nombre"] if cliente else "Cliente no encontrado",
            "total": venta["total"],
            "fecha": venta["fecha"],
            "estado": venta["estado"]
        })

    conexion.close()

    return render_template("ventas.html", ventas=ventas)
# ==========================================
# CANCELAR VENTA DESDE ADMINISTRACIÓN
# ==========================================

@app.route("/cancelar-venta/<int:id>", methods=["POST"])
def cancelar_venta(id):

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session["rol"] != "administradora":
        return redirect(url_for("tienda"))

    venta = coleccion_ventas.find_one({"id": id})

    if venta is None:
        flash("No se encontró la venta.")
        return redirect(url_for("ventas_admin"))

    if venta["estado"] == "Cancelada":
        flash("Esta venta ya está cancelada.")
        return redirect(url_for("ventas_admin"))

    detalles = list(
        coleccion_detalles.find({"venta_id": id})
    )

    for detalle in detalles:
        coleccion_productos.update_one(
            {"id": detalle["producto_id"]},
            {"$inc": {"stock": detalle["cantidad"]}}
        )

    coleccion_ventas.update_one(
        {"id": id},
        {"$set": {"estado": "Cancelada"}}
    )

    flash("Venta cancelada correctamente.")
    return redirect(url_for("ventas_admin"))

# ==========================================
# RECIBIR MENSAJES DEL FORMULARIO DE CONTACTO
# ==========================================

@app.route("/contacto", methods=["POST"])
def contacto():

    if "usuario" not in session:
        return redirect(url_for("login"))

    if session.get("rol") != "cliente":
        flash("Solo los clientes pueden enviar mensajes.")
        return redirect(url_for("administracion"))

    nombre = request.form.get("nombre", "").strip()
    correo = request.form.get("correo", "").strip()
    telefono = request.form.get("telefono", "").strip()
    asunto = request.form.get("asunto", "").strip()
    mensaje = request.form.get("mensaje", "").strip()

    if not all([nombre, correo, telefono, asunto, mensaje]):
        flash("Completa todos los campos.")
        return redirect(url_for("tienda") + "#contacto")

    if len(nombre) > 80 or len(correo) > 254 or len(telefono) > 20 or len(asunto) > 80 or len(mensaje) > 1000:
        flash("Uno de los campos supera la longitud permitida.")
        return redirect(url_for("tienda") + "#contacto")

    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", correo):
        flash("Escribe un correo válido.")
        return redirect(url_for("tienda") + "#contacto")

    conexion = conectar()

    try:
        cliente = conexion.execute(
            "SELECT id FROM usuarios WHERE usuario = ?",
            (session["usuario"],)
        ).fetchone()

        if cliente is None:
            flash("No se encontró tu cuenta.")
            return redirect(url_for("tienda") + "#contacto")

        fecha = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conexion.execute("""
            INSERT INTO mensajes_contacto
            (cliente_id, nombre, correo, telefono, asunto, mensaje, fecha)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            cliente["id"],
            nombre,
            correo,
            telefono,
            asunto,
            mensaje,
            fecha
        ))

        conexion.commit()
        flash("¡Tu mensaje se envió correctamente!")

    except sqlite3.Error:
        conexion.rollback()
        flash("No fue posible guardar tu mensaje. Inténtalo más tarde.")

    finally:
        conexion.close()

    return redirect(url_for("tienda") + "#contacto")

# ==========================================
# CERRAR SESIÓN
# ==========================================

@app.route("/cerrar-sesion")
def cerrar_sesion():

    session.clear()

    return redirect(url_for("login"))


# ==========================================
# EJECUTAR APLICACIÓN
# ==========================================

if __name__ == "__main__":

    crear_base_datos()
   
    migrar_datos_mongodb()

    app.run(debug=True)