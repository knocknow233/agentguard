import os


def largest_files(root, n=10):
    """TODO: broken on nested dirs"""
    return sorted(os.listdir(root))[:n]
