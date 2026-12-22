# Python-QuickFolderSynchro

# QuickFolderSynchro

*[Leer en Español](#español)*

---

## English

**QuickFolderSynchro** is a high-performance, cross-platform Python command-line utility designed to synchronize two directories (`source` and `target`) in one direction. It ensures the destination folder becomes an exact mirror of the source folder by copying new or modified files and removing orphaned files and subdirectories.

### Key Features
* **Native Recursion:** Processes deeply nested directory trees within a single process using Python's native recursion, avoiding subprocess overhead and external dependencies.
* **Incremental Synchronization:** Compares file size and modification timestamps (with a `0.0001s` float tolerance for cross-filesystem compatibility like NTFS to FAT32/exFAT) to copy only new or updated files.
* **Exact Mirroring (Orphan Cleanup):** Automatically deletes files and directories in the destination that no longer exist in the source.
* **Safe Filename Sanitization:** Replaces square brackets (`[]`) with hyphens (`--`) in destination filenames without modifying or risking read-only source directories.
* **Dual Logging System:** Automatically generates `.log` (activity and summary) and `Error.log` (exceptions) files in the script's directory.
* **Graceful Shutdown:** Intercepts `SIGINT` (`Ctrl+C`) and `SIGTERM` signals to finish the current file operation safely and flush logs before exiting.

### Requirements
* **Python 3.6 or higher**
* Uses only the Python Standard Library (`sys`, `os`, `shutil`, `signal`, `logging`, `pathlib`). No external packages (`pip`) are required to run the script.

### Usage
Run the script from your terminal passing the source and destination paths as arguments:

```bash
python QuickFolderSynchro.py <source_directory> <target_directory>
```

#### Example (Linux / macOS)
```bash
python3 QuickFolderSynchro.py /home/user/projects /mnt/backup/projects
```

#### Example (Windows)
```cmd
python QuickFolderSynchro.py "C:\Users\User\Documents" "D:\Backup\Documents"
```

> **Safety Confirmation:** Before making any changes, the script will ask you to type `Yes` to confirm the target directory path, preventing accidental data deletion.

### Packaging as a Standalone Executable (Nuitka)
You can compile `QuickFolderSynchro.py` into a standalone native binary using **Nuitka** so it can run on machines without Python installed.

1. **Install Nuitka:**
   ```bash
   pip install nuitka
   ```

2. **Compile to a single executable (`--onefile`):**
   * **Linux / macOS:**
     ```bash
     python3 -m nuitka --onefile --remove-output QuickFolderSynchro.py
     ```
   * **Windows (using MinGW64 or MSVC):**
     ```cmd
     python -m nuitka --onefile --remove-output QuickFolderSynchro.py
     ```
   *(Note: Since the script uses native recursion rather than calling `sys.argv[0]` via subprocesses, the compiled binary works out of the box without any extra environment flags).*

### Execution Flow Diagram

```mermaid
flowchart TD
    A([Start]) --> B[Initialize Logs & Signal Handlers]
    B --> C{Valid CLI Arguments?}
    C -- No --> E1([Exit Code 1])
    C -- Yes --> D{User Confirms Target 'Yes'?}
    D -- No --> E2([Exit Code 2])
    D -- Yes --> F{Source & Root Target Exist?}
    F -- No --> E3([Exit Code 3 / 4])
    F -- Yes --> G[Start sync_directories]

    subgraph Recursive Sync Loop
        G --> H{Signal Received?}
        H -- Yes --> Z
        H -- No --> I[Traverse Source Items]
        I --> J[Sanitize '' to '--' for Target Name]
        J --> K{Is Directory?}
        K -- Yes --> L[Queue Subdirectory]
        K -- No --> M{Exists in Target & Same Size/Time?}
        M -- Yes --> N[Skip File]
        M -- No --> O[Copy/Overwrite File]
        L & N & O --> P[Traverse Target Items]
        P --> Q{Exists in Valid Source Names?}
        Q -- Yes --> R[Keep Item]
        Q -- No --> S[Delete Orphan File/Dir]
        R & S --> T{More Subdirectories?}
        T -- Yes --> G
    end

    T -- No --> Z[Print & Log Summary]
    Z --> ZZ{Was Interrupted?}
    ZZ -- Yes --> E130([Exit Code 130])
    ZZ -- No --> E0([Exit Code 0])
```

### Exit Codes

| Code | Meaning |
| :--- | :--- |
| `0` | Synchronization completed successfully. |
| `1` | Invalid command-line arguments (expected 2 directory paths). |
| `2` | Operation aborted by the user during target confirmation. |
| `3` | The specified source directory does not exist. |
| `4` | The specified root destination directory does not exist. |
| `130` | Execution safely interrupted by user/system signal (`SIGINT` / `SIGTERM`). |
| `-1` | Unhandled system or I/O exception occurred (check `QuickFolderSynchroError.log`). |

### Log Files
Every execution overwrites two log files named after the script/executable:
1. **`QuickFolderSynchro.log`**: Records timestamps, synced paths, copied/skipped/deleted items, and a final statistical summary.
2. **`QuickFolderSynchroError.log`**: Records permission errors, I/O failures, or application errors.

The Basic and Advanced folders incorporate a C++ LogFileWriter class to store logs in a file

Basic: In the basic version, each process creates its own instance of the LogWriter class.

Advanced: The class used is an advanced version that implements a singleton
Problem: Although it is a singleton, it is at the process level, but in this case processes are launched recursively so a different singleton class is instantiated for each process

The difference between the basic version and the advanced version lies in the architecture and performance of the logging system (event recording).
While the first script uses Python’s standard `logging` module as an intermediary (synchronous), the second connects directly to an asynchronous C++ engine running in the background.

### Comparison Table

| Feature | Script 1 (Python logging Bridge) | Script 2 (Asynchronous C++ Singleton) |
| :--- | :--- | :--- |
| **Logger Architecture** | Uses Python's `logging.Handler` as an adapter to C++. | Directly calls a single instance (Singleton) in C++. |
| **Execution (Synchronous vs. Asynchronous)** | **Synchronous:** Python formats and sends each line one by one, waiting for C++. | **Asynchronous:** Starts a worker thread in C++ (`start_worker()`) that writes to disk without blocking Python. |
| **Output Files** | Explicitly creates `<script>.log` and `<script>Error.log` from Python. | File names and paths are managed internally by the C++ library. |
| **Debugging Metadata** | Logs date, time, level, and message. | Inspects the call stack (`sys._getframe`) to send the exact file/function name and line number to C++. |
| **Console Output (print)** | **Duplicates code:** performs a manual `print()` followed by `logger.info()`. | **Unified:** the `LOG_INFO(..., print_console=True)` method decides whether to print to the screen while saving to the log. |
| **Shutdown and Cleanup** | Uses `logging.shutdown()` inside a `finally` block. | Registers `atexit.register(writer_instance.freeze)` to flush the C++ thread queue before closing the program. |
| **Function Signatures** | Passes the `logger` object as a parameter in `sync_directories` and `handle_exception`. | Cleaner code by avoiding passing the `logger` variable through functions. |

---

The AdvancedPlus version ensures that the `LogFileWriter` class object acts as a singleton across all processes launched during the execution of this script, thereby making its execution more efficient.




======================================================================



---

## Español

**QuickFolderSynchro** es una utilidad de línea de comandos multiplataforma desarrollada en Python para sincronizar dos directorios (`origen` y `destino`) de forma unidireccional. Garantiza que la carpeta de destino sea un espejo exacto de la de origen, copiando archivos nuevos o modificados y eliminando archivos y subcarpetas huérfanas.

### Características Principales
* **Recursividad Nativa:** Procesa árboles de directorios profundos dentro de un único proceso mediante recursividad nativa en Python, eliminando la sobrecarga de subprocesos y dependencias externas.
* **Sincronización Incremental:** Compara el tamaño y la fecha de modificación de los archivos (con una tolerancia decimal de `0.0001s` para compatibilidad entre sistemas de archivos como NTFS y FAT32/exFAT) para copiar únicamente los archivos nuevos o actualizados.
* **Espejo Exacto (Limpieza de Huérfanos):** Elimina automáticamente en el destino aquellos archivos y carpetas que ya no existen en el origen.
* **Saneamiento Seguro de Nombres:** Reemplaza los corchetes (`[]`) por guiones (`--`) únicamente en los nombres de destino, protegiendo la carpeta de origen frente a modificaciones o errores de solo lectura.
* **Sistema Doble de Logs:** Genera automáticamente dos archivos de registro en la ruta del script: uno de actividad/resumen (`.log`) y otro exclusivo para errores (`Error.log`).
* **Cierre Controlado:** Intercepta las señales `SIGINT` (`Ctrl+C`) y `SIGTERM` para terminar de copiar el archivo en curso y guardar los registros antes de salir.

### Requisitos
* **Python 3.6 o superior**
* Utiliza únicamente la librería estándar de Python (`sys`, `os`, `shutil`, `signal`, `logging`, `pathlib`). No requiere instalar paquetes externos con `pip` para su ejecución normal.

### Uso
Ejecuta el script desde la terminal pasando la ruta de origen y la ruta de destino como argumentos:

```bash
python QuickFolderSynchro.py <directorio_origen> <directorio_destino>
```

#### Ejemplo (Linux / macOS)
```bash
python3 QuickFolderSynchro.py /home/usuario/proyectos /mnt/backup/proyectos
```

#### Ejemplo (Windows)
```cmd
python QuickFolderSynchro.py "C:\Users\Usuario\Documentos" "D:\Backup\Documentos"
```

> **Confirmación de Seguridad:** Antes de realizar cualquier modificación o borrado, el script solicitará escribir `Yes` para confirmar que la ruta de destino es correcta.

### Empaquetado como Ejecutable Independiente (Nuitka)
Puedes compilar `QuickFolderSynchro.py` en un binario nativo independiente utilizando **Nuitka** para ejecutarlo en equipos sin Python instalado.

1. **Instalar Nuitka:**
   ```bash
   pip install nuitka
   ```

2. **Compilar a un único archivo ejecutable (`--onefile`):**
   * **Linux / macOS:**
     ```bash
     python3 -m nuitka --onefile --remove-output QuickFolderSynchro.py
     ```
   * **Windows (usando MinGW64 o MSVC):**
     ```cmd
     python -m nuitka --onefile --remove-output QuickFolderSynchro.py
     ```
   *(Nota: Al emplear recursividad nativa en lugar de invocar subprocesos mediante `sys.argv[0]`, el ejecutable compilado funciona directamente sin necesidad de variables de entorno adicionales).*

### Diagrama de Flujo de Ejecución

```mermaid
flowchart TD
    A([Inicio]) --> B[Inicializar Logs y Manejadores de Señales]
    B --> C{¿Argumentos CLI Válidos?}
    C -- No --> E1([Salida Código 1])
    C -- Sí --> D{¿Usuario Confirma Destino 'Yes'?}
    D -- No --> E2([Salida Código 2])
    D -- Yes --> F{¿Existen Origen y Destino Raíz?}
    F -- No --> E3([Salida Código 3 / 4])
    F -- Sí --> G[Iniciar sync_directories]

    subgraph Bucle Recursivo de Sincronización
        G --> H{¿Señal Recibida?}
        H -- Sí --> Z
        H -- No --> I[Recorrer Elementos en Origen]
        I --> J[Sanear '' a '--' para Nombre Destino]
        J --> K{¿Es Directorio?}
        K -- Sí --> L[Encolar Subdirectorio]
        K -- No --> M{¿Existe en Destino con Mismo Tamaño/Fecha?}
        M -- Sí --> N[Omitir Archivo]
        M -- No --> O[Copiar / Sobrescribir Archivo]
        L & N & O --> P[Recorrer Elementos en Destino]
        P --> Q{¿Existe en Nombres Válidos de Origen?}
        Q -- Sí --> R[Conservar Elemento]
        Q -- No --> S[Eliminar Archivo/Carpeta Huérfana]
        R & S --> T{¿Más Subdirectorios?}
        T -- Sí --> G
    end

    T -- No --> Z[Mostrar y Registrar Resumen]
    Z --> ZZ{¿Fue Interrumpido?}
    ZZ -- Sí --> E130([Salida Código 130])
    ZZ -- No --> E0([Salida Código 0])
```

### Códigos de Salida (Exit Codes)

| Código | Significado |
| :--- | :--- |
| `0` | Sincronización completada con éxito. |
| `1` | Argumentos incorrectos (se esperan exactamente 2 rutas de directorio). |
| `2` | Operación cancelada por el usuario al no confirmar el directorio de destino. |
| `3` | El directorio de origen especificado no existe. |
| `4` | El directorio raíz de destino especificado no existe. |
| `130` | Ejecución interrumpida de forma segura por señal (`SIGINT` / `SIGTERM`). |
| `-1` | Excepción crítica del sistema o de entrada/salida (revisar `QuickFolderSynchroError.log`). |

### Archivos de Registro (Logs)
En cada ejecución se sobreescriben dos archivos basados en el nombre del script o ejecutable:
1. **`QuickFolderSynchro.log`**: Registra marcas de tiempo, rutas procesadas, archivos copiados/omitidos/eliminados y un resumen estadístico final.
2. **`QuickFolderSynchroError.log`**: Registra errores de permisos, fallos de lectura/escritura o excepciones de la aplicación.
Las carpetas Basic, Advanced y Advanced Plus incorporan una clase C++ LogFileWriter para almacenar logs en fichero

Basic : En la version basica cada proceso crea su propia instancia de la clase LogWriter

Advanced : La clase utilizada es una version avanzada que implementa un singleton
Problema : Aunque es un singleton, lo es a nivel de proceso, pero en este caso se lanzan procesos de forma recursiva por lo que se instancia una clase singleton distinta para cada proceso

La diferencia entre la versión básica y la version avanzada está en la arquitectura y el rendimiento del sistema de logs (registro de eventos).
Mientras que el primer script usa el módulo estándar logging de Python como intermediario (síncrono), el segundo se conecta directamente a un motor de C++ asíncrono en segundo plano.

### Tabla comparativa

| Característica | Script 1 (Puente con logging de Python) | Script 2 (Singleton C++ Asíncrono) |
| :--- | :--- | :--- |
| **Arquitectura del Logger** | Usa `logging.Handler` de Python como adaptador hacia C++. | Llama directamente a una instancia única (Singleton) en C++. |
| **Ejecución (Síncrono vs. Asíncrono)** | **Síncrono:** Python formatea y envía cada línea una por una, esperando a C++. | **Asíncrono:** Arranca un hilo trabajador en C++ (`start_worker()`) que escribe en disco sin frenar a Python. |
| **Archivos de salida** | Crea explícitamente `<script>.log` y `<script>Error.log` desde Python. | Los nombres y rutas de los archivos los gestiona internamente la librería C++. |
| **Metadatos de depuración** | Registra fecha, hora, nivel y mensaje. | Inspecciona la pila de llamadas (`sys._getframe`) para enviar el nombre del archivo/función y número de línea exacto a C++. |
| **Salida por consola (print)** | **Duplica código:** hace un `print()` manual y luego un `logger.info()`. | **Unificado:** el método `LOG_INFO(..., print_console=True)` decide si imprime en pantalla a la vez que guarda en el log. |
| **Cierre y limpieza** | Usa `logging.shutdown()` en un bloque `finally`. | Registra `atexit.register(writer_instance.freeze)` para vaciar la cola de hilos de C++ antes de cerrar el programa. |
| **Firma de funciones** | Pasa el objeto `logger` como parámetro en `sync_directories` y `handle_exception`. | Código más limpio al no tener que arrastrar la variable `logger` por las funciones. |

La version AdvancedPlus trata que el objeto de la clase LogFileWriter sea un singleton entre todos los procesos que se lanzan en la ejecución de este script puedenda así ser más eficiente su ejecución
