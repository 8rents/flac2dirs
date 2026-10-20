# `flac2dirs`

> *Sorts and renames flac files into new directory structure*

--

## installation

install python3 if not already installed

```
apt install python3
```

then install the following packages:

```
pip install mutagen pyyaml
```

make the `flac2dirs` executable

```
chmod +x flac2dirs/flac2dirs.py
```

Then symlink it `bin/` or anorher directory in your  shell path

```
ln -s flac2dirs/flac2dirs.py ~/bin/flac2dirs
```

You can optionally add a config file in `~/.config/flac2dirs/config.yml` or whatever your dotfiles folder is called.

This is the default config 

```
flac2dir:
  input: .
  output: ./flac2dirs
  copy: true
  safenames: true
  padzeros: true
  numbertotals: false
```

- input - input path
- output - output parh
- copy - false moves instead of 	copies the files
- safenames - false does not convert filenames to only use safe characters
- padzeros - false doe not prepend a zero onto the track or disc number for  totals higher than 10s or 100's
- numberstotal - true adds disctotal and tracktotal to file names. 
