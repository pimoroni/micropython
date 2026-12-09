# Test exceptions raised by a block device, and files left open over an unmount

try:
    import errno, gc, vfs

    vfs.VfsFat
    vfs.VfsLfs2
except (ImportError, AttributeError):
    print("SKIP")
    raise SystemExit


class RAMBlockDevice:
    ERASE_BLOCK_SIZE = 512

    def __init__(self, blocks):
        self.data = bytearray(blocks * self.ERASE_BLOCK_SIZE)
        self.fail = None
        self.fail_after_read = None

    def readblocks(self, block, buf, off=0):
        if self.fail:
            raise self.fail
        addr = block * self.ERASE_BLOCK_SIZE + off
        for i in range(len(buf)):
            buf[i] = self.data[addr + i]
        if self.fail_after_read:
            raise self.fail_after_read

    def writeblocks(self, block, buf, off=None):
        if self.fail:
            raise self.fail
        if off is None:
            off = 0
        addr = block * self.ERASE_BLOCK_SIZE + off
        for i in range(len(buf)):
            self.data[addr + i] = buf[i]

    def ioctl(self, op, arg):
        if op == 4:
            return len(self.data) // self.ERASE_BLOCK_SIZE
        if op == 5:
            return self.ERASE_BLOCK_SIZE
        if op == 6:
            if self.fail:
                raise self.fail
            return 0


try:
    bdev = RAMBlockDevice(50)
except MemoryError:
    print("SKIP-TOO-LARGE")
    raise SystemExit


def test_exceptions(vfs_class):
    print(vfs_class.__name__)
    bdev.fail = None
    vfs_class.mkfs(bdev)
    fs = vfs_class(bdev)
    with fs.open("a", "w") as f:
        f.write("a" * 600)

    for exc in (OSError("device failed"), KeyboardInterrupt(), ValueError("bad value")):
        f = fs.open("b", "w")
        bdev.fail = exc
        try:
            f.write("b" * 2048)
            f.flush()
        except Exception as e:
            print("write", type(e).__name__, e.args)
        except KeyboardInterrupt as e:
            print("write", type(e).__name__, e.args)
        bdev.fail = None
        try:
            f.close()
        except OSError:
            pass
        f.close()

        fs = vfs_class(bdev)
        with fs.open("a", "r") as f:
            print("a intact", f.read() == "a" * 600)


def test_partial_read(vfs_class, exc):
    print(vfs_class.__name__, type(exc).__name__)
    bdev.fail = None
    vfs_class.mkfs(bdev)
    fs = vfs_class(bdev)
    fs.mkdir("sub")
    with fs.open("sub/x", "w") as f:
        f.write("x")
    with fs.open("a", "w") as f:
        f.write("a")
    fs.stat("a")
    bdev.fail_after_read = exc
    try:
        fs.stat("sub/x")
    except Exception as e:
        print("stat", type(e).__name__, e.args)
    except KeyboardInterrupt as e:
        print("stat", type(e).__name__, e.args)
    bdev.fail_after_read = None
    with fs.open("b", "w") as f:
        pass
    fs = vfs_class(bdev)
    print(sorted(x[0] for x in fs.ilistdir()))


def test_unmount(vfs_class):
    print(vfs_class.__name__)
    bdev.fail = None
    vfs_class.mkfs(bdev)
    fs = vfs_class(bdev)
    vfs.mount(fs, "/ram")
    f = open("/ram/c", "w")
    f.write("c")
    vfs.umount("/ram")
    print([x[0] for x in fs.ilistdir()])
    fs = None
    for _ in range(4):
        gc.collect()
        bytearray(4096)
    try:
        f.write("c" * 2048)
        f.flush()
    except OSError as e:
        print("write after umount", e.errno == errno.EINVAL)
    try:
        f.close()
    except OSError as e:
        print("close after umount", e.errno == errno.EINVAL)
    f.close()
    f = None
    gc.collect()


try:
    test_exceptions(vfs.VfsFat)
    test_exceptions(vfs.VfsLfs2)
    test_partial_read(vfs.VfsFat, OSError("read failed"))
    test_partial_read(vfs.VfsFat, KeyboardInterrupt())
    test_unmount(vfs.VfsFat)
except MemoryError:
    print("SKIP-TOO-LARGE")
