# TTS Card Joiner

A Windows desktop tool that turns separate card images into a Tabletop Simulator deck.
Drop in your cards, arrange them on a sheet, and export the sheet image or a ready-to-spawn Saved Object.

## Features

- Several card sheets at once, each in its own tab, with a grid of up to 10 x 7
- Drag and drop images or folders from Explorer; extra sheets are created when one is full
- Swap, rotate, replace and remove cards, with undo and redo per sheet
- Hidden card support (the last slot of the sheet)
- Export a sheet as PNG, JPEG or WebP (thanks to @Chr1Z for the suggestion)
- Create a Tabletop Simulator Saved Object (`.json` plus thumbnail) straight from a sheet (thanks to @Chr1Z for the suggestion)
- Choose the number of copies per card, and give cards a name, description, tags and GM notes (thanks to @Chr1Z for the suggestion)
- Split an existing sheet image back into cards
- Save and reopen your work as a project file (`.tcjproj`)

## Screenshots
![TTS Card Joiner main window](TTSCardJoiner_main.png)

![TTS Card Joiner edit your saved deck](TTSCardJoiner_editor.png)

## Requirements

- Windows
- Python 3 with Pillow and tkinterdnd2

```powershell
py -3 -m pip install pillow tkinterdnd2
```

Without tkinterdnd2 the program still works, but you add images through **Add images** instead of drag and drop.

## Run

```powershell
py -3 TTSCardJoiner_v1.8.9.py
```

## Build an exe

Run `Build_TTSCardJoiner_v1.8.9.bat`. It installs what it needs, builds with PyInstaller and puts the exe next to the script.

## Quick start

1. Create a sheet and choose its columns and rows.
2. Drag your card images onto the sheet. Cards fill left to right, row by row.
3. Arrange them: drag one card onto another to swap, or right-click for more options.
4. Export the sheet as an image, or choose **Create TTS saved object**.
5. In Tabletop Simulator, open **Objects > Saved Objects** and spawn your deck.

A Saved Object points to image files on your own computer. Before other players can see the cards,
upload the images somewhere they can reach, for example with the Cloud Manager in Tabletop Simulator.

A sheet image needs at least 2 columns and 2 rows. A Saved Object can use a single row or column.

## Shortcuts

| Keys | Action |
|---|---|
| `Ctrl+N` / `Ctrl+W` | New sheet / close sheet |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Next / previous sheet |
| `Ctrl+O` | Add images |
| `Ctrl+I` | Import a sheet image and split it into cards |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo |
| `Delete` | Remove the selected card |
| `Ctrl+S` / `Ctrl+Shift+S` | Save project / save as |
| `Ctrl+Shift+O` | Open project |
| `Ctrl+E` / `Ctrl+Shift+E` | Export PNG / JPEG |
| `Ctrl+T` | Create TTS Saved Object |
| Mouse wheel | Zoom towards the pointer |
| Middle button + drag | Move around |
| `Ctrl+0` / `Ctrl+1` | Fit to window / 100% |

Double-click a tab for the sheet settings; middle-click it to close.

## History

This initially started out with a Powershell script (using ImageMagick) and about a year ago, converted the functionality in a rudimentary C# app. \
But I forced myself to rework this into Python after a crashcourse of pillow + tkinterdnd2. 

## AI Usage 

1 / Language : English is not my native language so AI was used to add descriptive text.\
2 / Concept : my initial design for the editor of the saved object took too much space, AI proposed a scroll wheel design (and I added the addition/substraction at the bottom).\
3 / Bugfixing : started out programming with py 2 years ago, let's face it : AI is faster at finding bugs.

## Disclaimer

This is an unofficial fan-made tool, not affiliated with the makers of Tabletop Simulator.
Only share card images you have the right to share.

## License

[MIT](LICENSE), Copyright (c) 2026 Herdemus
