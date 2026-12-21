from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from gguf import GGMLQuantizationType, GGUFReader

SOURCE = Path("/Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-Q4_K_M.gguf")
OPTIMIZED = Path(
    "/Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-noloop-headrow-Q4_K_M.gguf"
)
SOURCE_SHA256 = "7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7"
OPTIMIZED_SHA256 = "961212b2bc80407f922af9b8241065af2e8be5105f633cb9c3c48f10f20d4284"
ROW = 4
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
    parser.add_argument("--optimized", type=Path, default=OPTIMIZED)
    args = parser.parse_args()
    source = args.source.expanduser().resolve()
    optimized = args.optimized.expanduser().resolve()
    if source.stat().st_size != optimized.stat().st_size:
        raise SystemExit("GGUF file sizes differ")
    source_hash = sha256(source)
    optimized_hash = sha256(optimized)
    if source_hash != SOURCE_SHA256:
        raise SystemExit(f"unexpected source SHA-256: {source_hash}")
    if optimized_hash != OPTIMIZED_SHA256:
        raise SystemExit(f"unexpected optimized SHA-256: {optimized_hash}")

    reader = GGUFReader(str(source), "r")
    tensor = next((item for item in reader.tensors if item.name == "output.weight"), None)
    if tensor is None:
        raise SystemExit("source GGUF has no output.weight tensor")
    if tensor.tensor_type != GGMLQuantizationType.Q8_0:
        raise SystemExit(f"unexpected output.weight quantization: {tensor.tensor_type}")
    if len(tensor.shape) != 2 or int(tensor.shape[0]) != 2048:
        raise SystemExit(f"unexpected output.weight shape: {tensor.shape}")
    row_bytes = int(tensor.data.shape[1])
    target_start = int(tensor.data_offset) + ROW * row_bytes
    target_end = target_start + row_bytes
    if target_end > int(tensor.data_offset) + int(tensor.n_bytes):
        raise SystemExit("target row exceeds output.weight tensor")

    changed_target_bytes = 0
    changed_outside_bytes = 0
    compared = 0
    with source.open("rb") as left, optimized.open("rb") as right:
        offset = 0
        while left_chunk := left.read(CHUNK_SIZE):
            right_chunk = right.read(len(left_chunk))
            if len(left_chunk) != len(right_chunk):
                raise SystemExit("short read while comparing GGUF files")
            chunk_end = offset + len(left_chunk)
            overlap_start = max(offset, target_start)
            overlap_end = min(chunk_end, target_end)
            if overlap_start >= overlap_end:
                changed_outside_bytes += sum(
                    a != b for a, b in zip(left_chunk, right_chunk, strict=True)
                )
            else:
                prefix = overlap_start - offset
                suffix = overlap_end - offset
                changed_outside_bytes += sum(
                    a != b for a, b in zip(left_chunk[:prefix], right_chunk[:prefix], strict=True)
                )
                changed_target_bytes += sum(
                    a != b
                    for a, b in zip(
                        left_chunk[prefix:suffix], right_chunk[prefix:suffix], strict=True
                    )
                )
                changed_outside_bytes += sum(
                    a != b for a, b in zip(left_chunk[suffix:], right_chunk[suffix:], strict=True)
                )
            compared += len(left_chunk)
            offset = chunk_end
    result = {
        "passed": changed_target_bytes > 0 and changed_outside_bytes == 0,
        "source": str(source),
        "source_sha256": source_hash,
        "optimized": str(optimized),
        "optimized_sha256": optimized_hash,
        "bytes_compared": compared,
        "tensor": tensor.name,
        "tensor_shape": [int(value) for value in tensor.shape],
        "tensor_quantization": tensor.tensor_type.name,
        "edited_row": ROW,
        "edited_row_byte_offset": target_start,
        "edited_row_bytes": row_bytes,
        "changed_bytes_in_target_row": changed_target_bytes,
        "changed_bytes_outside_target_row": changed_outside_bytes,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
