"""setup.py — oh-bridge: Bridge between OpenClaw and Hermes."""
from setuptools import setup, find_packages

with open("README.md", encoding="utf-8") as f:
    long_description = f.read()

setup(
    name="oh-bridge",
    version="0.1.0",
    description="Bridge between OpenClaw (right brain) and Hermes (left brain)",
    long_description=long_description,
    long_description_content_type="text/markdown",
    author="Dual Brain Team",
    packages=find_packages(),
    python_requires=">=3.10",
    entry_points={
        "console_scripts": [
            "oh-bridge=oh_bridge.cli:main",
        ],
    },
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
    ],
)
