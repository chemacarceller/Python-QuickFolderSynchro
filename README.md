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

The Basic, Advanced and Advanced Plus folders incorporate a C++ LogFileWriter class to store logs in a file

Basic: The class used is a Basic version 

Advanced: The class used is an advanced version that implements a singleton, the class was developed to store games in Godot and has been adapted to this Python script
Problem: Although it is a singleton, it is at the process level, but in this case processes are launched recursively so a different singleton class is instantiated for each process

Advanced plus: The class used in Advanced is adapted to generate a singleton between processes, establishing a memory region where the only singleton instance is stored and accessible by any process, this implies a level jump in the C++ class

Testing:

After testing all four versions, I obtained the following data:

Compared to the version without C++ (Python only), the Basic version improves performance by 4.75%, the Advanced version by 6.03%, and the Advanced Plus version by 6.74%.

Compared to the Basic (C++) version, the Advanced version improves performance by 1.16%, and the Advanced Plus version by 2.11%.

Compared to the Advanced (C++) version, the Advanced Plus version improves performance by 0.96%.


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

Basic : La clase utilizada es una version Basic 

Advanced : La clase utilizada es una version avanzada que implementa un singleton, la clase se desarrolló para almacenar los juegos en Godot y ha sido adaptada a este script de Python
Problema : Aunque es un singleton, lo es a nivel de proceso, pero en este caso se lanzan procesos de forma recursiva por lo que se instancia una clase singleton distinta para cada proceso

Advanced Plus : Se adapta la clase utilizada en Advanced para generar un singleton entre procesos, estableciendo una región de memoria donde se almacena la única instancia singleton siendo accesible por cualquier proceso, esto implica un salto de nivel en la clase C++

Testing :

Una vez testeadas las 4 versiones he obtenido los siguientes datos :

Respecto a la version sin C++ (python only) la version Basic mejora el rendimiento en un 4.75%, la version Advanced en un 6.03% y la version Advanced Plus en un 6.74%

Respecto a la version Basic (C++) la version Advanced mejora el rendimiento en un 1,16%, la versión Advanced Plus 2.11%

Respecto a la version Advanced (C++) la version Advanced Plus mejora el rendimiento en un 0.96%
