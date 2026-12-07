# Building on Windows (native, no WSL2)

Ounce2NX runs on Windows without WSL2. The desktop app and its C++/Python
code are already cross-platform (`src/gui` builds for Windows; the engine
branches on `os.name`); what was missing was a Windows build of the prebuilt
**toolkit** and a Windows **bundle**. Both are produced by the `windows`
GitHub Actions workflow — no WSL2, and no devkitPro on the Windows host.

## How it fits together

Three kinds of code:

- **Switch binaries** (`build/o2n-game.nso`, `build/Ounce2NX.nro`) — ARM code
  that runs on the console, identical on every host. Built once in the
  devkitPro Linux container and reused.
- **Host tools** (`hacbrewpack.exe`, `o2n-uam.exe`, the `.NET` translator
  `external/xlate/`, `npdmtool.exe`, `nacptool.exe`) — x86-64 Windows programs.
- **The desktop app** (`ounce2nx-gui.exe`) — borealis on SDL2.

Only the host tools and the app are Windows-specific, and none of them need
devkitPro: they build with MSYS2/MinGW, the .NET 10 SDK and Python.

## Getting a build

Run the workflow (**Actions → windows → Run workflow**, or push a `v*` tag)
and download the `Ounce2NX-windows-x86_64.zip` artifact. Unzip it anywhere and
run `Ounce2NX.bat` (or `bin\ounce2nx-gui.exe`). On first start the app installs
its tools into `%LOCALAPPDATA%\Ounce2NX`.

## Building it on a Windows machine by hand

Install [MSYS2](https://www.msys2.org/) and, in a **MINGW64** shell:

```bash
pacman -S --needed git make patch curl tar diffutils findutils \
  autoconf automake libtool bison flex \
  mingw-w64-x86_64-toolchain mingw-w64-x86_64-cmake mingw-w64-x86_64-ninja \
  mingw-w64-x86_64-meson mingw-w64-x86_64-python mingw-w64-x86_64-python-pip \
  mingw-w64-x86_64-python-mako mingw-w64-x86_64-pkgconf mingw-w64-x86_64-lz4
```

Install the [.NET 10 SDK](https://dotnet.microsoft.com/download) and make sure
`dotnet` is on the `PATH`. The Switch binaries (`build/o2n-game.nso`,
`build/Ounce2NX.nro`) are host-independent — take them from a release, the
`switch` CI job, or a Linux `make app` — and put them under `build/`. Then:

```bash
O2N_XLATE_SELF_CONTAINED=1 ./scripts/build-shader-tools.sh
./scripts/build-hacbrewpack.sh
./scripts/build-switch-tools.sh
./scripts/build-gui.sh
python scripts/build-toolkit.py --out dist
python scripts/pack-windows.py --gui build/gui --toolkit dist --out out
```

`out/Ounce2NX-windows-x86_64.zip` is the bundle.

## Runtime notes

- **ffmpeg** (movie re-encoding only): install ffmpeg with libvpx (VP9) from
  ffmpeg.org and put it on the `PATH`. Everything else is bundled.
- **File dialogs** use the native Windows pickers (portable-file-dialogs).
- **prod.keys**: packing a title needs your own console's keyset, as on Linux.
- **SD-card transfer**: USB/MTP (via `gio`) is Linux-only. On Windows use the
  FTP or mounted-card-folder transfer.
- Building the tools *from source inside the app* is still Linux-only; on
  Windows the app uses the prebuilt toolkit in the bundle.
