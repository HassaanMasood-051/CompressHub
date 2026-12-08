import heapq
import json
import os
import subprocess
import time
import zipfile
from collections import Counter
from PIL import Image
from pypdf import PdfReader, PdfWriter


# ==========================================
# 1. CUSTOM HUFFMAN ALGORITHM (FOR TEXT)
# ==========================================

class HuffmanNode:
    def __init__(self, char=None, freq=0, left=None, right=None):
        self.char = char
        self.freq = freq
        self.left = left
        self.right = right

    # Heap ko batane ke liye ke choti frequency wala node pehle aaye
    def __lt__(self, other):
        return self.freq < other.freq


def build_huffman_codes(text: str) -> dict:
    # Step 1: Har character ki ginti (frequency) karein
    counts = Counter(text)

    # Agar text mein sirf 1 hi unique character ho (e.g. "aaaa")
    if len(counts) == 1:
        only_char = next(iter(counts))
        return {only_char: "0"}

    # Step 2: Har character ko chote node mein daal kar min-heap banayein
    heap = [HuffmanNode(char=ch, freq=freq) for ch, freq in counts.items()]
    heapq.heapify(heap)

    # Step 3: Sab se kam frequency wale 2 nodes ko jor kar tree banayein
    while len(heap) > 1:
        left = heapq.heappop(heap)
        right = heapq.heappop(heap)
        merged = HuffmanNode(freq=left.freq + right.freq, left=left, right=right)
        heapq.heappush(heap, merged)

    # Step 4: Tree par chal kar left ke liye "0" aur right ke liye "1" code dein
    codes = {}

    def walk_tree(node, current_code):
        if node is None:
            return
        if node.char is not None:
            codes[node.char] = current_code
            return
        walk_tree(node.left, current_code + "0")
        walk_tree(node.right, current_code + "1")

    walk_tree(heap[0], "")
    return codes


def compress_text_file(input_path: str, output_path: str):
    with open(input_path, "r", encoding="utf-8", errors="ignore") as f:
        text = f.read()

    if not text:
        raise ValueError("Empty text file cannot be compressed.")

    codes = build_huffman_codes(text)

    # Poore text ko "0" aur "1" ki string mein badlein
    bit_string = "".join(codes[ch] for ch in text)

    # Aakhri byte ko 8 bits poora karne ke liye padding lagayein
    padding = (8 - len(bit_string) % 8) % 8
    bit_string += "0" * padding

    # Har 8 bits ko 1 asli byte mein pack karein
    packed_bytes = bytearray()
    for i in range(0, len(bit_string), 8):
        byte_chunk = bit_string[i : i + 8]
        packed_bytes.append(int(byte_chunk, 2))

    # Header mein codes aur padding save karein taake decompress ho sake
    header = json.dumps({"codes": codes, "padding": padding}).encode("utf-8")
    header_len = len(header).to_bytes(4, "big")

    with open(output_path, "wb") as out:
        out.write(header_len + header + bytes(packed_bytes))


def decompress_text_file(huff_path: str, output_txt_path: str):
    with open(huff_path, "rb") as f:
        header_len = int.from_bytes(f.read(4), "big")
        header = json.loads(f.read(header_len).decode("utf-8"))
        packed_bytes = f.read()

    codes = header["codes"]
    padding = header["padding"]

    # Code -> Character ka ulta dictionary banayein
    reverse_codes = {code: ch for ch, code in codes.items()}

    # Bytes ko wapas "0" aur "1" ki string banayein
    bit_string = "".join(f"{byte:08b}" for byte in packed_bytes)
    if padding > 0:
        bit_string = bit_string[:-padding]

    # Bits parh kar wapas asli characters jorein
    decoded_chars = []
    current_bits = ""
    for bit in bit_string:
        current_bits += bit
        if current_bits in reverse_codes:
            decoded_chars.append(reverse_codes[current_bits])
            current_bits = ""

    with open(output_txt_path, "w", encoding="utf-8") as out:
        out.write("".join(decoded_chars))


# ==========================================
# 2. OTHER FILE TYPES (ZIP, IMAGE, PDF, VIDEO)
# ==========================================

def compress_zip_file(input_path: str, output_zip_path: str):
    with zipfile.ZipFile(output_zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        zf.write(input_path, arcname=os.path.basename(input_path))


def decompress_zip_file(zip_path: str, extract_folder: str):
    os.makedirs(extract_folder, exist_ok=True)
    with zipfile.ZipFile(zip_path, "r") as zf:
        zf.extractall(extract_folder)


def compress_image_file(input_path: str, output_path: str):
    img = Image.open(input_path)
    ext = os.path.splitext(output_path)[1].lower()

    if ext in (".jpg", ".jpeg"):
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img.save(output_path, "JPEG", optimize=True, quality=60)
    elif ext == ".webp":
        img.save(output_path, "WEBP", quality=60)
    else:
        # PNG ke liye optimize=True
        img.save(output_path, "PNG", optimize=True)


def compress_pdf_file(input_path: str, output_path: str):
    reader = PdfReader(input_path)
    writer = PdfWriter()
    for page in reader.pages:
        page.compress_content_streams()
        writer.add_page(page)
    with open(output_path, "wb") as f:
        writer.write(f)


def compress_video_file(input_path: str, output_path: str):
    # FFmpeg command video ka size kam karne ke liye (CRF 28)
    cmd = [
        "ffmpeg", "-y", "-i", input_path,
        "-vcodec", "libx264", "-crf", "28",
        "-preset", "fast", output_path
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


# ==========================================
# 3. MAIN HELPER FUNCTION (WITH STATS)
# ==========================================

def compress_any_file(input_path: str, output_dir: str, original_filename: str) -> dict:
    os.makedirs(output_dir, exist_ok=True)
    ext = os.path.splitext(original_filename)[1].lower()
    base_name = os.path.splitext(original_filename)[0]

    original_size = os.path.getsize(input_path)
    start_time = time.perf_counter()

    if ext == ".txt":
        category = "text"
        algorithm = "Custom Huffman Coding"
        out_name = f"{base_name}_compressed.huff"
        output_path = os.path.join(output_dir, out_name)
        compress_text_file(input_path, output_path)

    elif ext in (".jpg", ".jpeg", ".png", ".webp"):
        category = "image"
        algorithm = "Pillow Image Optimization"
        out_name = f"{base_name}_compressed{ext}"
        output_path = os.path.join(output_dir, out_name)
        compress_image_file(input_path, output_path)

    elif ext == ".pdf":
        category = "pdf"
        algorithm = "pypdf Stream Compression"
        out_name = f"{base_name}_compressed.pdf"
        output_path = os.path.join(output_dir, out_name)
        compress_pdf_file(input_path, output_path)

    elif ext in (".mp4", ".mkv", ".avi", ".mov"):
        category = "video"
        algorithm = "FFmpeg H.264 (CRF 28)"
        out_name = f"{base_name}_compressed.mp4"
        output_path = os.path.join(output_dir, out_name)
        compress_video_file(input_path, output_path)

    else:
        # Koi bhi doosri file ya archive ZIP mein compress hogi
        category = "zip"
        algorithm = "ZIP Deflate (Level 9)"
        out_name = f"{base_name}_compressed.zip"
        output_path = os.path.join(output_dir, out_name)
        compress_zip_file(input_path, output_path)

    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    compressed_size = os.path.getsize(output_path)

    if original_size > 0:
        saved_pct = round(((original_size - compressed_size) / original_size) * 100, 2)
    else:
        saved_pct = 0.0

    return {
        "stored_path": output_path,
        "compressed_filename": out_name,
        "file_category": category,
        "algorithm_used": algorithm,
        "original_size": original_size,
        "compressed_size": compressed_size,
        "space_saved_percent": saved_pct,
        "time_taken_ms": elapsed_ms,
    }