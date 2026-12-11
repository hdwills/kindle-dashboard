"""Run with LuaJIT 2.1 via lupa; no Kindle/system commands are executed."""
from pathlib import Path
import os
import sys
import tempfile
import argparse

from lupa.luajit21 import LuaRuntime

base = Path(__file__).resolve().parents[1]
lua = LuaRuntime(encoding=None, unpack_returned_tuples=True)
logic_path = (base / 'kindle/dashboard.koplugin/logic.lua').as_posix().encode()
logic = lua.eval(b'dofile')(logic_path)
lua.globals().Logic = logic
import datetime
for text, expected in [
    ('2026-11-29T00:00:00+08:00', '2026-11-29T06:10:00+08:00'),
    ('2026-11-29T06:09:59+08:00', '2026-11-29T06:10:00+08:00'),
    ('2026-11-29T06:10:00+08:00', '2026-11-29T12:10:00+08:00'),
    ('2026-11-29T12:09:59+08:00', '2026-11-29T12:10:00+08:00'),
    ('2026-11-29T12:10:00+08:00', '2026-11-29T18:10:00+08:00'),
    ('2026-11-29T18:09:59+08:00', '2026-11-29T18:10:00+08:00'),
    ('2026-11-29T18:10:00+08:00', '2026-11-30T06:10:00+08:00'),
    ('2026-11-29T23:59:59+08:00', '2026-11-30T06:10:00+08:00'),
    ('2026-11-30T22:09:59+00:00', '2026-12-01T06:10:00+08:00'),
    ('2026-12-31T23:59:59+08:00', '2027-01-01T06:10:00+08:00'),
]:
    assert logic.nextUpdate(datetime.datetime.fromisoformat(text).timestamp()) == datetime.datetime.fromisoformat(expected).timestamp()
png = (base / 'docs/preview.png').read_bytes()
assert logic.validPNG(png)
for data in [b'', b'<html>404</html>', png[:-12], png[:16] + b'\0\0\0\1' + png[20:], png+b'x']:
    assert not logic.validPNG(data)

lua.execute(b'''
local class = {}
function class:extend(o) o=o or {}; o.__index=o; return setmetatable(o,{__index=self}) end
function class:new(o) o=o or {}; setmetatable(o,{__index=self}); if o.init then o:init() end; return o end
UI={tasks={}, screens={}}
function UI:scheduleIn(delay,fn) assert(type(fn)=='function'); self.tasks[fn]=delay end
function UI:unschedule(fn) assert(type(fn)=='function'); self.tasks[fn]=nil end
function UI:show(w) self.screens[w]=true end
function UI:close(w) self.screens[w]=nil end
function UI:setDirty() end
local settings=class:extend{}
function settings:readSetting(k) return self[k] end
function settings:saveSetting(k,v) self[k]=v end
function settings:delSetting(k) self[k]=nil end
function settings:isTrue(k) return self[k]==true end
function settings:flush() end
STATE=settings:new{}
G_reader_settings=settings:new{screensaver_type='cover',screensaver_show_message=true}
Device={screen={},powerd={},wakeup_mgr={tasks={}}}
function Device:isKindle() return true end
function Device.screen:getWidth() return 758 end
function Device.screen:getHeight() return 1024 end
function Device.powerd:toggleSuspend() Device.toggles=(Device.toggles or 0)+1 end
function Device.powerd:getPowerdState() return Device.screen_saver_mode and 'screenSaver' or 'active' end
function Device.powerd:readyToSuspend(delay) self.ready_arg=delay; self:setRtcWakeup(80) end
function Device.powerd:setRtcWakeup(delay) self.rtc_arg=delay end
function Device.powerd:wakeupFromSuspend(arg) self.wake_arg=arg end
ORIGINAL_READY=Device.powerd.readyToSuspend
function Device.wakeup_mgr:addTask(delay,fn) self.tasks[fn]=delay end
function Device.wakeup_mgr:removeTasks(_,fn) self.tasks[fn]=nil end
Net={connected=true,radio=false}
function Net:isConnected() return self.connected end
function Net:isWifiOn() return self.radio end
function Net:enableWifi(cb) self.callback=cb; return true end
function Net:disableWifi() self.radio=false; self.disabled=true end
Image={}
function Image:getWidth() return 758 end
function Image:getHeight() return 1024 end
function Image:free() self.freed=true end
Decoder={}
function Decoder:renderImageFile() if self.fail then return nil end; return Image end
HTTP={code=200}
function HTTP.request(req)
    assert(type(req.create)=='function')
    local conn=req.create(); conn:connect('example.com',443)
    assert(conn.sock.host=='example.com' and conn.sock.servername=='example.com' and conn.sock.ipv4)
    if HTTP.throw then error('connection failed') end
    req.sink(PNG); req.sink(nil); return 1,HTTP.code
end
Socket={}
function Socket:set_timeout() self.timed=true end
function Socket:reset_timeout() self.timed=false end
package.loaded['device']=Device
package.loaded['ui/uimanager']=UI
package.loaded['ui/widget/container/widgetcontainer']=class
package.loaded['ui/widget/container/inputcontainer']=class
package.loaded['ui/widget/imagewidget']=class
package.loaded['ui/gesturerange']=class
package.loaded['ui/geometry']=class
package.loaded['ui/network/manager']=Net
package.loaded['ui/widget/infomessage']=class
package.loaded['ui/widget/buttondialog']=class
package.loaded['luasettings']={open=function() return STATE end}
package.loaded['ui/renderimage']=Decoder
package.loaded['socket.http']=HTTP
package.loaded['socketutil']=Socket
package.loaded['logger']={info=function() end}
TCP={}
function TCP:settimeout() return 1 end
function TCP:connect(host) self.host=host; return 1 end
function TCP:sni(host) self.servername=host; return 1 end
function TCP:dohandshake() return 1 end
RawSocket={tcp=function() error('IPv6 is unavailable') end}
ORIGINAL_TCP=RawSocket.tcp
function RawSocket.tcp4()
    if RawSocket.fail then return nil,'IPv4 socket creation failed' end
    return setmetatable({ipv4=true},{__index=TCP})
end
function RawSocket.try(value,err) if not value then error(err) end; return value end
package.loaded['socket']=RawSocket
package.loaded['ssl']={wrap=function(sock) return sock end}
package.loaded['ltn12']={}
package.loaded['socket.url']={}
COMMANDS={}
os.execute=function(cmd) COMMANDS[#COMMANDS+1]=cmd end
''')
parser = argparse.ArgumentParser()
parser.add_argument('--luasec-file', type=Path, help='Optionally exercise the actual KOReader common/ssl/https.lua')
args = parser.parse_args()
if args.luasec_file:
    lua.globals().package.loaded[b'ssl.https'] = lua.execute(args.luasec_file.read_bytes())
else:
    lua.globals().package.loaded[b'ssl.https'] = lua.execute(b'''
return {tcp=function()
    return function()
        return {sock=RawSocket.try(RawSocket.tcp()), connect=function(self,host,port)
            self.sock:connect(host,port); self.sock:sni(host); return 1
        end}
    end
end}
''')
transport=lua.eval(b'dofile')((base/'kindle/dashboard.koplugin/transport.lua').as_posix().encode())
lua.globals().Transport=transport
lua.execute(b'''
local c=Transport.createIPv4(); c:connect('example.com',443)
assert(c.sock.ipv4 and c.sock.servername=='example.com')
assert(RawSocket.tcp==ORIGINAL_TCP)
RawSocket.fail=true
local ok=pcall(Transport.createIPv4); assert(not ok and RawSocket.tcp==ORIGINAL_TCP)
RawSocket.fail=false
''')
lua.globals().PNG = png
def posix_rename(source, destination):
    try:
        os.replace(source, destination)
        return True
    except OSError as exc:
        return None, str(exc).encode()
lua.globals().os.rename = posix_rename
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root / 'client.lua').write_text('return {url="https://example.com/dashboard.png"}', encoding='utf-8')
    (root / 'dashboard.png').write_bytes(b'previous-image')
    source = (base / 'kindle/dashboard.koplugin/main.lua').read_bytes()
    source = source.replace(b'local plugin_dir = debug.getinfo(1, "S").source:sub(2):match("(.*/)")', b'local plugin_dir = "' + (base/'kindle/dashboard.koplugin').as_posix().encode() + b'/"')
    source = source.replace(b'local root = "/mnt/us/dashboard/"', b'local root = "' + root.as_posix().encode() + b'/"')
    lua.globals().Plugin = lua.execute(source)
    lua.execute(b"client=Plugin:new{ui={menu={registerToMainMenu=function() end}}}; client:start(); client.transfer_timer()")
    assert (root/'dashboard.png').read_bytes() == png
    lua.execute(b'''
assert(client.active and not client.busy and STATE.enabled)
assert(G_reader_settings.screensaver_type=='disable')
assert(G_reader_settings.screensaver_show_message==false)
assert(Device.wakeup_mgr.tasks[client.rtc])
assert(UI.tasks[client.sleep_timer]==8)
assert(not Socket.timed and Image.freed and Net.disabled)
assert(RawSocket.tcp==ORIGINAL_TCP)
Device.powerd:readyToSuspend(10); assert(Device.powerd.ready_arg==10 and Device.powerd.rtc_arg==80)
HTTP.code=404
local ok=client:download(); assert(not ok)
HTTP.code=200; HTTP.throw=true
ok=client:download(); assert(not ok and not Socket.timed)
HTTP.throw=false; Decoder.fail=true
ok=client:download(); assert(not ok)
Decoder.fail=false
''')
    assert (root/'dashboard.png').read_bytes() == png, 'failed download replaced old image'
    lua.execute(b'''
local ok,result=client:download(); assert(ok and result=='unchanged')
client:onSuspend(); assert(UI.tasks[client.timer]==nil)
assert(Device.wakeup_mgr.tasks[client.rtc])
Device.screen_saver_mode=true; client.rtc(); assert(client.alarm_due and Device.toggles==1)
Device.screen_saver_mode=false; client:onResume(); client.resume_timer()
client.transfer_timer()
assert(not client.alarm_due)
assert(client.next_epoch==Logic.nextUpdate(os.time()))
client:controls()
local dismissed=client.dialog
assert(dismissed)
dismissed.tap_close_callback()
UI:close(dismissed)
assert(client.dialog==nil and UI.tasks[client.sleep_timer]==8)
local toggles=Device.toggles
client.sleep_timer()
assert(Device.toggles==toggles+1)
Net.connected=false; client:update(); assert(client.busy)
client.connect_timeout(); assert(not client.busy)
assert(client.next_epoch==Logic.nextUpdate(os.time()))
local late=Net.callback; late(); assert(not client.busy)
client:controls()
local visible=client.dialog
client:stop()
assert(client.dialog==nil and UI.screens[visible]==nil)
assert(not client.active and not STATE.enabled)
assert(Device.wakeup_mgr.tasks[client.rtc]==nil)
assert(Device.powerd.readyToSuspend==ORIGINAL_READY)
assert(G_reader_settings.screensaver_type=='cover' and G_reader_settings.screensaver_show_message==true)
assert(G_reader_settings.screensaver_delay==nil)
assert(next(UI.tasks)==nil)
''')
print('PASS: LuaJIT syntax, Beijing schedule, PNG validation, IPv4 factory/restoration/SNI, atomic replacement, failure preservation, Wi-Fi timeout, suspend/RTC/resume, power hooks cleanup and settings restoration.')
