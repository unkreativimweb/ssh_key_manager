# SSH-KeyManager

> vibecoded slop bs

## usage:
### Linux/WSL
```bash
mkdir -p ~/.local/bin
nano ~/.local/bin/ssh-manager   # Code einfügen und speichern
chmod +x ~/.local/bin/ssh-manager
```
in bashrc verankern:
```bash
echo 'alias sshman="python3 ~/.local/bin/ssh-manager"' >> ~/.bashrc && source ~/.bashrc
```


### Win 
> <User> ersetzen!
```powershell
New-Item -ItemType Directory -Force -Path C:\Users\<User>\bin
code C:\Users\<User>\bin\ssh_manager.py   # Code einfügen und speichern
```