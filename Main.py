# Main.py
import sys
import pandas as pd
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QFileDialog, QMessageBox, QLabel, QTableView, QComboBox
)
from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex


# ---------- Modelo para mostrar DataFrames en QTableView ----------
class PandasModel(QAbstractTableModel):
    def __init__(self, df=pd.DataFrame(), parent=None):
        super().__init__(parent)
        self._df = df.copy()

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._df.index)

    def columnCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._df.columns)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        if role == Qt.DisplayRole:
            val = self._df.iat[index.row(), index.column()]
            return "" if pd.isna(val) else str(val)
        return None

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if role != Qt.DisplayRole:
            return None
        if orientation == Qt.Horizontal:
            return str(self._df.columns[section])
        return str(self._df.index[section])

    def set_df(self, df: pd.DataFrame):
        self.beginResetModel()
        self._df = df.copy()
        self.endResetModel()


# ------------------------- Ventana principal ----------------------------
class MainWindow(QMainWindow):
    """
    Flujo:
      1) Cargar estudiantes.csv (id_estudiante, nombre, apellido, ...).
      2) Cargar materias_paralelos.csv
         (id_materia, nombre_materia, semestre, id_paralelo, nombre_paralelo, cupo, docente, aula).
      3) Elegir semestre (o 'Todos').
      4) Ejecutar asignaciones → un paralelo por materia para cada estudiante (round-robin con cupo).
      5) Guardar asignaciones.csv
    """
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Asignación de Paralelos - Mini (materias unificadas)")
        self.resize(1150, 720)

        # Data en memoria
        self.df_est = pd.DataFrame()
        self.df_matpar = pd.DataFrame()
        self.df_asig = pd.DataFrame()

        # UI
        central = QWidget(); self.setCentralWidget(central)
        root = QVBoxLayout(central)

        # Botonera
        row_top = QHBoxLayout()
        self.btn_est = QPushButton("Cargar estudiantes.csv")
        self.btn_matpar = QPushButton("Cargar materias_paralelos.csv")
        self.btn_asignar = QPushButton("Ejecutar asignaciones")
        self.btn_guardar = QPushButton("Guardar asignaciones.csv")
        row_top.addWidget(self.btn_est)
        row_top.addWidget(self.btn_matpar)

        row_top.addWidget(QLabel("Semestre:"))
        self.cmb_sem = QComboBox()
        self.cmb_sem.addItem("Todos")
        self.cmb_sem.setFixedWidth(120)
        row_top.addWidget(self.cmb_sem)

        row_top.addWidget(self.btn_asignar)
        row_top.addWidget(self.btn_guardar)
        root.addLayout(row_top)

        # Info
        self.lbl_info = QLabel("Cargue estudiantes y materias+paralelos.")
        root.addWidget(self.lbl_info)

        # Tablas
        self.tbl_est = QTableView(); self.model_est = PandasModel(); self.tbl_est.setModel(self.model_est)
        self.tbl_matpar = QTableView(); self.model_matpar = PandasModel(); self.tbl_matpar.setModel(self.model_matpar)
        self.tbl_asig = QTableView(); self.model_asig = PandasModel(); self.tbl_asig.setModel(self.model_asig)

        root.addWidget(QLabel("Estudiantes"))
        root.addWidget(self.tbl_est, stretch=1)

        root.addWidget(QLabel("Materias + Paralelos"))
        root.addWidget(self.tbl_matpar, stretch=1)

        root.addWidget(QLabel("Asignaciones"))
        root.addWidget(self.tbl_asig, stretch=2)

        # Conexiones
        self.btn_est.clicked.connect(self.cargar_estudiantes)
        self.btn_matpar.clicked.connect(self.cargar_materias_paralelos)
        self.btn_asignar.clicked.connect(self.ejecutar_asignacion)
        self.btn_guardar.clicked.connect(self.guardar_asignaciones)

    # -------------------------- Cargas --------------------------------
    def cargar_estudiantes(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir estudiantes.csv", "", "CSV (*.csv)")
        if not path: return
        try:
            df = pd.read_csv(path)
        except Exception as e:
            return QMessageBox.critical(self, "Error", f"No se pudo leer estudiantes:\n{e}")
        cols_min = {"id_estudiante", "nombre", "apellido"}
        if not cols_min.issubset(df.columns):
            return QMessageBox.warning(self, "Formato estudiantes",
                "Columnas mínimas: id_estudiante, nombre, apellido")
        self.df_est = df
        self.model_est.set_df(df)
        self._update_info()

    def cargar_materias_paralelos(self):
        path, _ = QFileDialog.getOpenFileName(self, "Abrir materias_paralelos.csv", "", "CSV (*.csv)")
        if not path: return
        try:
            df = pd.read_csv(path)
        except Exception as e:
            return QMessageBox.critical(self, "Error", f"No se pudo leer materias_paralelos:\n{e}")

        cols_min = {
            "id_materia", "nombre_materia", "semestre",
            "id_paralelo", "nombre_paralelo", "cupo"
        }
        if not cols_min.issubset(df.columns):
            return QMessageBox.warning(
                self, "Formato materias_paralelos",
                "Columnas mínimas requeridas:\n"
                "id_materia, nombre_materia, semestre, id_paralelo, nombre_paralelo, cupo"
            )
        # normalizar tipos
        df["cupo"] = pd.to_numeric(df["cupo"], errors="coerce").fillna(0).astype(int)
        df["semestre"] = pd.to_numeric(df["semestre"], errors="coerce").fillna(0).astype(int)

        self.df_matpar = df
        self.model_matpar.set_df(df.drop(columns=["id_paralelo"], errors="ignore"))

        # poblar combo de semestres
        self.cmb_sem.clear()
        self.cmb_sem.addItem("Todos")
        for s in sorted(df["semestre"].dropna().unique().tolist()):
            self.cmb_sem.addItem(str(int(s)))

        self._update_info()

    def _update_info(self):
        self.lbl_info.setText(
            f"Estudiantes: {len(self.df_est)} | "
            f"Filas Materias+Paralelos: {len(self.df_matpar)} | "
            f"Semestres: {', '.join(self._semestres_text())}"
        )

    def _semestres_text(self):
        if self.df_matpar.empty: return []
        return [str(int(s)) for s in sorted(self.df_matpar["semestre"].dropna().unique().tolist())]

    # ---------------------- Asignación automática ----------------------
    def ejecutar_asignacion(self):
        if self.df_est.empty or self.df_matpar.empty:
            return QMessageBox.information(
                self, "Falta información",
                "Carga estudiantes y materias_paralelos primero."
            )

        # Filtrar por semestre seleccionado
        sem_sel = self.cmb_sem.currentText()
        if sem_sel != "Todos":
            sem = int(sem_sel)
            df_mp = self.df_matpar[self.df_matpar["semestre"] == sem].copy()
        else:
            df_mp = self.df_matpar.copy()

        if df_mp.empty:
            return QMessageBox.information(self, "Sin datos",
                                           "No hay materias+paralelos para el semestre seleccionado.")

        # Agrupar por materia → lista de paralelos con cupo
        grupos = {
            mid: g[["id_paralelo", "nombre_paralelo", "cupo", "id_materia", "nombre_materia", "semestre"]]
                  .reset_index(drop=True)
            for mid, g in df_mp.groupby("id_materia", dropna=False)
        }

        # Validación: materias sin paralelos con cupo > 0
        sin_cupo_total = []
        for mid, g in grupos.items():
            if (g["cupo"] <= 0).all():
                sin_cupo_total.append(mid)

        asignaciones = []
        estudiantes = self.df_est.reset_index(drop=True)

        # Para cada estudiante, asignar un paralelo por materia (round-robin con cupo)
        for _, est in estudiantes.iterrows():
            for mid, tabla in grupos.items():
                # buscar el primer paralelo con cupo
                idx = None
                for i in range(len(tabla)):
                    if tabla.loc[i, "cupo"] > 0:
                        idx = i
                        break

                if idx is not None:
                    pid = tabla.loc[idx, "id_paralelo"]
                    tabla.loc[idx, "cupo"] -= 1
                    # mover ese paralelo al final (round-robin)
                    fila = tabla.loc[[idx]].copy()
                    tabla = pd.concat([tabla.drop(index=idx), fila], ignore_index=True)
                    grupos[mid] = tabla.reset_index(drop=True)

                    asignaciones.append({
                        "id_estudiante": est.get("id_estudiante"),
                        "nombre": est.get("nombre"),
                        "apellido": est.get("apellido"),
                        "id_materia": mid,
                        "nombre_materia": tabla.loc[len(tabla)-1, "nombre_materia"],  # mismo nombre
                        "semestre": int(tabla.loc[len(tabla)-1, "semestre"]),
                        "id_paralelo": pid,
                        "nombre_paralelo": fila["nombre_paralelo"].values[0]
                    })
                else:
                    # sin cupo en esta materia
                    mname = tabla["nombre_materia"].iloc[0] if not tabla.empty else ""
                    ssem = int(tabla["semestre"].iloc[0]) if not tabla.empty else None
                    asignaciones.append({
                        "id_estudiante": est.get("id_estudiante"),
                        "nombre": est.get("nombre"),
                        "apellido": est.get("apellido"),
                        "id_materia": mid,
                        "nombre_materia": mname,
                        "semestre": ssem,
                        "id_paralelo": None,
                        "nombre_paralelo": None
                    })

        self.df_asig = pd.DataFrame(asignaciones)
        cols = ["id_estudiante", "nombre", "apellido",
                "id_materia", "nombre_materia", "semestre",
                "id_paralelo", "nombre_paralelo"]
        self.df_asig = self.df_asig[cols].sort_values(
            by=["id_estudiante", "semestre", "id_materia"]
        ).reset_index(drop=True)

        self.model_asig.set_df(self.df_asig.drop(columns=["id_paralelo"], errors="ignore"))
        sin_cupo = self.df_asig["id_paralelo"].isna().sum()
        QMessageBox.information(self, "Asignación completada",
                                f"Registros: {len(self.df_asig)}\nSin cupo: {sin_cupo}")

    # --------------------------- Guardar -------------------------------
    def guardar_asignaciones(self):
        if self.df_asig.empty:
            return QMessageBox.information(self, "Nada que guardar",
                                           "Ejecuta la asignación primero.")
        path, _ = QFileDialog.getSaveFileName(
            self, "Guardar asignaciones", "asignaciones.csv", "CSV (*.csv)"
        )
        if not path:
            return
        try:
            self.df_asig.to_csv(path, index=False, encoding="utf-8-sig")
        except Exception as e:
            return QMessageBox.critical(self, "Error", f"No se pudo guardar:\n{e}")
        QMessageBox.information(self, "Listo", f"Archivo guardado en:\n{path}")


# ------------------------------ Main ------------------------------------
if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())
