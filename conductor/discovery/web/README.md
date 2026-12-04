# Local newspaper

Open `index.html` directly in a browser. No server, installation or network request is needed.

The reader includes dated editions, searchable history, edition-type filtering and previous/next navigation. Edition URLs use stable filename-based fragments, so browser history and bookmarks work. Earlier skills briefings remain clearly labeled.

After writing a new dated report in `conductor/discovery/`, rebuild with:

```sh
python3 conductor/discovery/web/build.py
```

The builder reads `YYYY-MM-DD.md` and `YYYY-MM-DD-newspaper.md`; it never changes source reports. Newspaper editorial operating notes stay in Markdown and are omitted from the reading view. The HTML embeds the complete archive for offline use. Keep private reports local; this is not a publication workflow.
