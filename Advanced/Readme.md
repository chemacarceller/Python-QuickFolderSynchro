# Building the LogFileWriter C++ Extension

*[Leer en Español](#español)*

---

## English

This document explains how to compile `LogFileWriter.cpp` into a native Python binary extension using `setup.py` and `pybind11`. Compiling this module is required before running `QuickFolderSynchro.py` or packaging it with Nuitka.

### 1. Prerequisites
* **Python 3.7 or higher**
* **A C++17 compatible compiler:**
  * **Windows:** Microsoft Visual C++ (MSVC) via *Visual Studio Build Tools* (select the "Desktop development with C++" workload).
  * **Linux:** `g++` (GCC 7+) or `clang++` along with Python development headers (`sudo apt install build-essential python3-dev` on Debian/Ubuntu).
  * **macOS:** Xcode Command Line Tools (`xcode-select --install`).
* **Python build packages:**
  ```bash
  pip install pybind11 setuptools
  ```

### 2. How `setup.py` Works
The `setup.py` script automates the compilation bridge between C++ and Python:
* **OS Detection (`sys.platform`):** Automatically selects `/std:c++17` on Windows (MSVC syntax) and `-std=c++17` on Linux/macOS (GCC/Clang syntax).
* **Header Resolution (`pybind11.get_include()`):** Locates the `pybind11` C++ headers automatically inside your active Python environment.
* **Target Extension:** Compiles `LogFileWriter.cpp` into a dynamically linked library that Python imports directly as `import LogFileWriter`.

### 3. Compilation Commands

#### Option A: Local Build (Recommended for development & Nuitka)
Builds the binary and places it directly in the current project directory:
```bash
python setup.py build_ext --inplace
```
* **Output on Windows:** `LogFileWriter.cp3XX-win_amd64.pyd`
* **Output on Linux:** `LogFileWriter.cpython-3XX-x86_64-linux-gnu.so`

#### Option B: Environment Installation
Installs the compiled module directly into your active Python environment's `site-packages` folder so it can be imported from any directory:
```bash
pip install .
```

### 4. Cleaning Build Artifacts
To remove temporary compilation folders (`build/`) and recompile from scratch:
* **Linux / macOS:** `rm -rf build/ *.so`
* **Windows (CMD):** `rmdir /s /q build & del *.pyd`

---

## Español

Este documento explica cómo compilar `LogFileWriter.cpp` en una extensión binaria nativa para Python utilizando `setup.py` y `pybind11`. Compilar este módulo es un paso obligatorio antes de ejecutar `QuickFolderSynchro.py` o empaquetarlo con Nuitka.

### 1. Requisitos Previos
* **Python 3.7 o superior**
* **Un compilador compatible con C++17:**
  * **Windows:** Microsoft Visual C++ (MSVC) mediante *Visual Studio Build Tools* (seleccionando la carga de trabajo "Desarrollo para el escritorio con C++").
  * **Linux:** `g++` (GCC 7+) o `clang++` junto con las cabeceras de desarrollo de Python (`sudo apt install build-essential python3-dev` en Debian/Ubuntu).
  * **macOS:** Xcode Command Line Tools (`xcode-select --install`).
* **Paquetes de compilación de Python:**
  ```bash
  pip install pybind11 setuptools
  ```

### 2. Funcionamiento de `setup.py`
El script `setup.py` automatiza la integración entre el código C++ y Python:
* **Detección del Sistema Operativo (`sys.platform`):** Aplica automáticamente `/std:c++17` en Windows (sintaxis MSVC) y `-std=c++17` en Linux/macOS (sintaxis GCC/Clang).
* **Resolución de Cabeceras (`pybind11.get_include()`):** Localiza automáticamente los archivos `.h` de `pybind11` dentro de tu entorno activo de Python.
* **Extensión Resultante:** Compila `LogFileWriter.cpp` en una librería dinámica que Python puede importar directamente mediante `import LogFileWriter`.

### 3. Comandos de Compilación

#### Opción A: Compilación Local (Recomendada para desarrollo y Nuitka)
Compila el binario y lo coloca directamente en la carpeta raíz del proyecto:
```bash
python setup.py build_ext --inplace
```
* **Resultado en Windows:** `LogFileWriter.cp3XX-win_amd64.pyd`
* **Resultado en Linux:** `LogFileWriter.cpython-3XX-x86_64-linux-gnu.so`

#### Opción B: Instalación en el Entorno Python
Instala el módulo compilado dentro de la carpeta `site-packages` de tu entorno virtual o global para poder importarlo desde cualquier ruta:
```bash
pip install .
```

### 4. Limpieza de Archivos Temporales
Para eliminar las carpetas temporales de compilación (`build/`) y recompilar desde cero:
* **Linux / macOS:** `rm -rf build/ *.so`
* **Windows (CMD):** `rmdir /s /q build & del *.pyd`

