"""
Device utilities for Apple Silicon MPS support
"""
import os
import torch
import torch.distributed as dist


def get_device():
    """Get the best available device (MPS, CUDA, or CPU)"""
    if torch.cuda.is_available():
        return torch.device("cuda")
    elif hasattr(torch, 'backends') and hasattr(torch.backends, 'mps') and torch.backends.mps.is_available():
        return torch.device("mps")
    else:
        return torch.device("cpu")


def get_distributed_backend():
    """Get the appropriate distributed backend for the current device"""
    device = get_device()
    if device.type == "cuda":
        return "nccl"
    else:
        # MPS doesn't support distributed training, fall back to gloo
        # Note: This will effectively disable distributed training for MPS
        return "gloo"


def is_distributed_available():
    """Check if distributed training is available for current device"""
    device = get_device()
    return device.type == "cuda" and "LOCAL_RANK" in os.environ


def setup_device_and_distributed():
    """Setup device and distributed training if available"""
    device = get_device()
    rank = 0
    world_size = 1
    
    # Only setup distributed if using CUDA and in distributed environment
    if device.type == "cuda" and "LOCAL_RANK" in os.environ:
        dist.init_process_group(backend="nccl")
        rank = dist.get_rank()
        world_size = dist.get_world_size()
        torch.cuda.set_device(int(os.environ["LOCAL_RANK"]))
    elif device.type == "mps":
        print("INFO: MPS detected - distributed training not supported, using single device")
    
    return device, rank, world_size


def move_to_device(obj, device=None):
    """Move tensor or dict of tensors to device"""
    if device is None:
        device = get_device()
    
    if isinstance(obj, torch.Tensor):
        return obj.to(device)
    elif isinstance(obj, dict):
        return {k: v.to(device) if isinstance(v, torch.Tensor) else v for k, v in obj.items()}
    else:
        return obj


def get_device_name():
    """Get human-readable device name"""
    device = get_device()
    if device.type == "cuda":
        return f"CUDA ({torch.cuda.get_device_name()})"
    elif device.type == "mps":
        return "Apple Silicon (MPS)"
    else:
        return "CPU"


def load_checkpoint_to_device(checkpoint_path, device=None):
    """Load checkpoint with appropriate device mapping"""
    if device is None:
        device = get_device()
    
    map_location = str(device)
    return torch.load(checkpoint_path, map_location=map_location)