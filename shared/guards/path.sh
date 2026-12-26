# Puts the checked pkill, killall and pgrep first, also in shells that ssh starts. Read by zsh and by login shells of bash.
case ":$PATH:" in
  ":$HOME/.local/share/stop-guard:"*) ;;
  *) PATH="$HOME/.local/share/stop-guard:$PATH"; export PATH ;;
esac
