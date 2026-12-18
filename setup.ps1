# One-time setup on a new Windows machine. From the project folder run:
#   powershell -ExecutionPolicy Bypass -File setup.ps1
# Installs what is missing (Node, Python, Blender) with winget, then the project's packages
# and the free SD-Turbo model (~3 GB download in total).

function Install-IfMissing($found, $id) {
    if (-not $found) {
        Write-Host "Installing $id ..."
        winget install --id $id -e --source winget --accept-source-agreements --accept-package-agreements
    }
}

Install-IfMissing (Get-Command node -ErrorAction SilentlyContinue) 'OpenJS.NodeJS.LTS'
Install-IfMissing (Get-Command py -ErrorAction SilentlyContinue) 'Python.Python.3.13'
Install-IfMissing (Test-Path 'C:\Program Files\Blender Foundation\*\blender.exe') 'BlenderFoundation.Blender'

# Pick up the PATH entries the installers just added.
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'Machine') + ';' + [Environment]::GetEnvironmentVariable('Path', 'User')

npm install
if ($LASTEXITCODE) { throw 'npm install failed' }

if (-not (Test-Path .venv)) { py -3 -m venv .venv }
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install --upgrade pip
& $py -m pip install torch --index-url https://download.pytorch.org/whl/cpu
& $py -m pip install diffusers transformers accelerate pillow
if ($LASTEXITCODE) { throw 'pip install failed' }

Write-Host 'Downloading the SD-Turbo model (about 2.5 GB, once) ...'
& $py -c "from diffusers import AutoPipelineForImage2Image as P; P.from_pretrained('stabilityai/sd-turbo')"

npm test
Write-Host ''
Write-Host 'Done. Start the app with:  npm start   then open http://localhost:5173'
