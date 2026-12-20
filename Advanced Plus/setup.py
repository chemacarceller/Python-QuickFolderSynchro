import sys
from setuptools import setup, Extension
import pybind11

# Select C++17 compiler flag automatically depending on the OS
if sys.platform == "win32":
    cpp_args = ["/std:c++17"]
else:
    cpp_args = ["-std=c++17"]

ext_modules = [
    Extension(
        "LogFileWriter",
        ["LogFileWriter.cpp"],
        include_dirs=[pybind11.get_include()],
        language="c++",
        extra_compile_args=cpp_args,
    ),
]

setup(
    name="LogFileWriter",
    version="1.0.0",
    description="High-performance asynchronous C++ logging module for Python",
    ext_modules=ext_modules,
)

