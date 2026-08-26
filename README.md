# Photoroom Background Remover (Guest Mode)

A Python tool to automatically remove image backgrounds using Photoroom with
anonymous guest authentication.

## Installation

```bash
pip install curl_cffi Pillow
```

## Usage

### 1. Run Example Script

Place an image (e.g. `test.jpg`) in the project root and run:

```bash
python example.py
```

### 2. Python Code Integration

```python
from src.remove_bg import BackgroundRemover

remover = BackgroundRemover()

remover.remove_background(
    input_image="test.jpg",
    output_image="result_no_bg.png"
)
```

## Author & Project

- **Author:** Dauit Suragan ([@davidsuragan](https://github.com/davidsuragan))
- **Used in:** [Ziat Express](https://ziat-express.netlify.app)
