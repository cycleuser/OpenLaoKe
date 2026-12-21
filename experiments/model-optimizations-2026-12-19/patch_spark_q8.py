from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

import numpy as np
from gguf import GGMLQuantizationType, GGUFReader
from gguf.quants import dequantize, quantize

SOURCE = Path("/Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-Q8_0.gguf")
OUTPUT = Path("/Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-Q8_0-noloop-headrow.gguf")
DELTA = Path(__file__).resolve().parent / "delta4_17.f32"
SOURCE_SHA256 = "8d96279c95ae2be111576f3f599880598be0922efee15069b4d7e4dd96ef6ed4"
DELTA_SHA256 = "a800a1d44d55b5bb973a1aa44c543d32bb437c06b2e5211f1922b081fa9016fd"
TENSOR = "output.weight"
ROW = 4
NE0 = 2048
CHUNK_SIZE = 8 * 1024 * 1024


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--delta", type=Path, default=DELTA)
    parser.add_argument("--row", type=int, default=ROW)
    parser.add_argument("--allow-unpinned-source", action="store_true")
    args = parser.parse_args()
    source = args.source.expanduser().resolve()
    output = args.output.expanduser().resolve()
    delta_path = args.delta.expanduser().resolve()
    if output.exists():
        raise SystemExit(f"Refusing to overwrite existing file: {output}")
    source_hash = sha256(source)
    if not args.allow_unpinned_source and source_hash != SOURCE_SHA256:
        raise SystemExit(f"unexpected source SHA-256: {source_hash}")
    delta_hash = sha256(delta_path)
    if delta_hash != DELTA_SHA256:
        raise SystemExit(f"unexpected delta SHA-256: {delta_hash}")
    delta = np.fromfile(delta_path, dtype="<f4")
    if delta.shape != (NE0,):
        raise SystemExit(f"unexpected delta shape: {delta.shape}")

    reader = GGUFReader(str(source), "r")
    tensor = next((item for item in reader.tensors if item.name == TENSOR), None)
    if tensor is None:
        raise SystemExit(f"source GGUF has no {TENSOR} tensor")
    if tensor.tensor_type != GGMLQuantizationType.Q8_0:
        raise SystemExit(f"unexpected {TENSOR} quantization: {tensor.tensor_type}")
    if len(tensor.shape) != 2 or int(tensor.shape[0]) != NE0:
        raise SystemExit(f"unexpected {TENSOR} shape: {tensor.shape}")
    if not 0 <= args.row < int(tensor.shape[1]):
        raise SystemExit(f"row {args.row} out of range")
    raw = np.asarray(tensor.data)
    row_bytes = int(raw.shape[1])
    old_row = np.asarray(raw[args.row : args.row + 1], dtype=np.uint8).copy()
    dequantized = dequantize(old_row, tensor.tensor_type).reshape(-1)
    if dequantized.shape != (NE0,):
        raise SystemExit(f"unexpected dequantized shape: {dequantized.shape}")
    patched = (dequantized + delta).astype(np.float32).reshape(1, NE0)
    new_row = np.asarray(quantize(patched, tensor.tensor_type), dtype=np.uint8).reshape(
        1, row_bytes
    )
    changed_in_row = int(np.sum(new_row.reshape(-1) != old_row.reshape(-1)))
    if changed_in_row == 0:
        raise SystemExit("delta produced no changed bytes")
    target_start = int(tensor.data_offset) + args.row * row_bytes
    target_end = target_start + row_bytes
    if target_end > source.stat().st_size:
        raise SystemExit("target row exceeds source file")

    fd, partial_name = tempfile.mkstemp(
        prefix=".spark-q8-patch-", suffix=".partial", dir=output.parent
    )
    os.close(fd)
    partial = Path(partial_name)
    try:
        shutil.copyfile(source, partial)
        with partial.open("r+b") as handle:
            handle.seek(target_start)
            handle.write(new_row.tobytes())
            handle.flush()
            os.fsync(handle.fileno())
        with source.open("rb") as left, partial.open("rb") as right:
            offset = 0
            changed_outside = 0
            changed_inside = 0
            if left.seek(0, os.SEEK_END) != right.seek(0, os.SEEK_END):
                raise SystemExit("patched file size differs")
            left.seek(0)
            right.seek(0)
            while left_chunk := left.read(CHUNK_SIZE):
                right_chunk = right.read(len(left_chunk))
                chunk_end = offset + len(left_chunk)
                overlap_start = max(offset, target_start)
                overlap_end = min(chunk_end, target_end)
                if overlap_start >= overlap_end:
                    changed_outside += sum(
                        a != b for a, b in zip(left_chunk, right_chunk, strict=True)
                    )
                else:
                    prefix = overlap_start - offset
                    suffix = overlap_end - offset
                    changed_outside += sum(
                        a != b
                        for a, b in zip(left_chunk[:prefix], right_chunk[:prefix], strict=True)
                    )
                    changed_inside += sum(
                        a != b
                        for a, b in zip(
                            left_chunk[prefix:suffix], right_chunk[prefix:suffix], strict=True
                        )
                    )
                    changed_outside += sum(
                        a != b
                        for a, b in zip(left_chunk[suffix:], right_chunk[suffix:], strict=True)
                    )
                offset = chunk_end
        expected_inside = int(np.sum(new_row.reshape(-1) != old_row.reshape(-1)))
        if changed_outside != 0 or changed_inside != expected_inside:
            raise SystemExit(
                f"patch verification failed: inside={changed_inside}, "
                f"outside={changed_outside}, expected_inside={expected_inside}"
            )
        if partial.stat().st_size != source.stat().st_size:
            raise SystemExit("patched file size mismatch")
        os.chmod(partial, 0o644)
        os.link(partial, output)
        partial.unlink()
        result = {
            "passed": True,
            "source": str(source),
            "source_sha256": source_hash,
            "output": str(output),
            "output_sha256": sha256(output),
            "delta": str(delta_path),
            "delta_sha256": delta_hash,
            "tensor": TENSOR,
            "tensor_quantization": tensor.tensor_type.name,
            "edited_row": args.row,
            "edited_row_byte_offset": target_start,
            "edited_row_bytes": row_bytes,
            "changed_bytes_in_target_row": changed_inside,
            "changed_bytes_outside_target_row": changed_outside,
            "bytes_compared": offset,
            "output_bytes": output.stat().st_size,
        }
        report = Path(__file__).resolve().parent / "spark_q8_patch_report.json"
        report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            partial.unlink()
        raise
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
