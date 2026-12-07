"""
Compila el ejecutable (PyInstaller, en carpeta) y, si se pide, el instalador (Inno Setup 6).
Lo usan crear_exe_windows.bat (en la PC) y GitHub Actions (al publicar una versión),
así los dos generan exactamente lo mismo.

Uso:  .venv\\Scripts\\python.exe construir.py               -> dist\\Simulador_MiniSplit_ERP\\
      .venv\\Scripts\\python.exe construir.py --instalador  -> además dist\\Instalar_Simulador_MiniSplit_ERP.exe
                                                              y dist\\version.json
"""
import json
import os
import shutil
import subprocess
import sys

RAIZ = os.path.dirname(os.path.abspath(__file__))
os.chdir(RAIZ)
sys.path.insert(0, RAIZ)
from version import ARCHIVO_VERSION, NOMBRE_EXE, VERSION   # noqa: E402

SEP = ";" if os.name == "nt" else ":"


def compilar_exe():
    import PyInstaller.__main__
    args = ["--noconfirm", "--clean", "--windowed", "--onedir", "--name", NOMBRE_EXE,
            "--collect-all", "CoolProp", "--collect-submodules", "OpenGL",
            "--exclude-module", "pyqtgraph.examples", "--exclude-module", "tkinter",
            "--exclude-module", "pkg_resources", "--exclude-module", "setuptools"]
    if os.path.exists("logo_erp.ico"):
        args += ["--icon", "logo_erp.ico"]
    for archivo in ("logo_erp.ico", "logo_erp.png"):      # archivos que la app carga con resource_path()
        if os.path.exists(archivo):
            args += ["--add-data", f"{archivo}{SEP}."]
    PyInstaller.__main__.run(args + ["main.py"])
    print(f"Ejecutable: dist\\{NOMBRE_EXE}\\{NOMBRE_EXE}.exe")


def buscar_iscc():
    candidatos = [shutil.which("ISCC"), shutil.which("iscc")]
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        if base:
            candidatos.append(os.path.join(base, "Inno Setup 6", "ISCC.exe"))
    return next((c for c in candidatos if c and os.path.exists(c)), None)


def compilar_instalador():
    iscc = buscar_iscc()
    if not iscc:
        print("No se encontró Inno Setup 6 (ISCC.exe). Instálalo desde https://jrsoftware.org/isdl.php "
              "o deja que GitHub Actions genere el instalador.")
        return False
    subprocess.run([iscc, f"/DAppVersion={VERSION}", "instalador.iss"], check=True)
    with open(os.path.join("dist", ARCHIVO_VERSION), "w", encoding="utf-8") as f:
        json.dump({"version": VERSION}, f)
    print("Instalador: dist\\Instalar_Simulador_MiniSplit_ERP.exe")
    return True


if __name__ == "__main__":
    compilar_exe()
    if "--instalador" in sys.argv and not compilar_instalador():
        sys.exit(1)
