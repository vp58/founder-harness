"""Standalone synthetic Colab test. Run remotely only after separate authorization."""
import json
import sys

def expected(n):
    return n*(n-1)*(2*n-1)//6

if __name__ == "__main__":
    if sys.argv[1:] == ["--offline"]:
        assert expected(1024) == sum(i*i for i in range(1024))
        print("CPU reference checked; no GPU claim")
        sys.exit()
    import torch
    if not torch.cuda.is_available():
        sys.exit("No CUDA device; cannot verify GPU execution")
    x = torch.arange(1024, device="cuda", dtype=torch.int64)
    result = (x*x).sum()
    if not result.is_cuda or result.item() != expected(1024):
        sys.exit("GPU verification failed")
    print(json.dumps(dict(device=torch.cuda.get_device_name(),sum_squares=result.item())))
