local Device = require("device")
if not Device:isKindle() then return { disabled = true } end

local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local InputContainer = require("ui/widget/container/inputcontainer")
local ImageWidget = require("ui/widget/imagewidget")
local GestureRange = require("ui/gesturerange")
local Geom = require("ui/geometry")
local NetworkMgr = require("ui/network/manager")
local InfoMessage = require("ui/widget/infomessage")
local ButtonDialog = require("ui/widget/buttondialog")
local LuaSettings = require("luasettings")
local RenderImage = require("ui/renderimage")
local http = require("socket.http")
local socketutil = require("socketutil")
local logger = require("logger")
local plugin_dir = debug.getinfo(1, "S").source:sub(2):match("(.*/)")
local logic = dofile(plugin_dir .. "logic.lua")
local transport = dofile(plugin_dir .. "transport.lua")
local root = "/mnt/us/dashboard/"

local View = InputContainer:extend{ covers_fullscreen = true }
function View:init()
    self.dimen = Geom:new{ x=0, y=0, w=Device.screen:getWidth(), h=Device.screen:getHeight() }
    self.ges_events = { Tap = { GestureRange:new{ ges="tap", range=self.dimen } } }
    self[1] = ImageWidget:new{
        file=root .. "dashboard.png", file_do_cache=false,
        width=self.dimen.w, height=self.dimen.h, scale_factor=0,
    }
end
function View:onTap() self.owner:controls(); return true end

local Dashboard = WidgetContainer:extend{ name="dashboard", is_doc_only=false }

function Dashboard:log(message)
    logger.info("Dashboard:", message)
    local path = root .. "client.log"
    local old = io.open(path, "rb")
    if old then
        local size = old:seek("end"); old:close()
        if size and size > 65536 then os.rename(path, path .. ".old") end
    end
    local f = io.open(path, "ab")
    if f then f:write(os.date("!%Y-%m-%dT%H:%M:%SZ"), " ", tostring(message), "\n"); f:close() end
end

function Dashboard:init()
    self.state = LuaSettings:open(root .. "client-state.lua")
    local ok, config = pcall(dofile, root .. "client.lua")
    self.config = ok and type(config)=="table" and config or {}
    self.timer = function() self:due() end
    self.rtc = function()
        if not self.active then return end
        self:log("RTC alarm fired")
        self.alarm_due = true
        if Device.screen_saver_mode then Device.powerd:toggleSuspend() else self:due() end
    end
    self.sleep_timer = function()
        if self.active and not self.busy and not self.dialog and not Device.screen_saver_mode then
            self:log("Requesting sleep after update")
            Device.powerd:toggleSuspend()
        elseif self.active then
            self:log("Sleep deferred; busy=" .. tostring(self.busy)
                .. " menu=" .. tostring(self.dialog~=nil)
                .. " screensaver=" .. tostring(Device.screen_saver_mode))
        end
    end
    self.connect_timeout = function()
        if self.busy then self:finish(false, "Wi-Fi connection timed out") end
    end
    self.transfer_timer = function() self:transfer() end
    self.ui.menu:registerToMainMenu(self)
    self.start_timer = function()
        if self.state:isTrue("enabled") then self:start() end
    end
    UIManager:scheduleIn(2, self.start_timer)
end

function Dashboard:powerState()
    local ok, state = pcall(Device.powerd.getPowerdState, Device.powerd)
    return ok and tostring(state) or "unavailable"
end

function Dashboard:installWakeDiagnostics()
    self.power_hooks = {}
    for _, name in ipairs({"readyToSuspend", "setRtcWakeup", "wakeupFromSuspend"}) do
        local original = Device.powerd[name]
        if type(original)=="function" then
            local wrapper = function(powerd, arg)
                if self.active then
                    self:log("Power event " .. name .. " arg=" .. tostring(arg)
                        .. " state=" .. self:powerState()
                        .. " remaining=" .. tostring(self.next_epoch and self.next_epoch-os.time()))
                end
                return original(powerd, arg)
            end
            self.power_hooks[name] = {original=original, wrapper=wrapper}
            Device.powerd[name] = wrapper
        end
    end
end

function Dashboard:networkDiagnostics()
    local route = io.open("/proc/net/route", "r")
    if route then
        local text = route:read("*a"); route:close()
        self:log("IPv4 route table: " .. text:gsub("[\r\n]+", " | "))
    end
end

function Dashboard:addToMainMenu(items)
    items.desktop_dashboard = {
        text="桌面看板", sorting_hint="more_tools",
        callback=function() if self.active then self:controls() else self:start() end end,
    }
end

function Dashboard:showImage()
    if self.view then UIManager:close(self.view) end
    self.view = View:new{ owner=self }
    UIManager:show(self.view)
    UIManager:setDirty(self.view, "full")
end

function Dashboard:arm(epoch)
    UIManager:unschedule(self.timer)
    if Device.wakeup_mgr then Device.wakeup_mgr:removeTasks(nil, self.rtc) end
    self.next_epoch = epoch
    if not self.active then return end
    local delay = math.max(1, epoch-os.time())
    UIManager:scheduleIn(delay, self.timer)
    if Device.wakeup_mgr then Device.wakeup_mgr:addTask(delay, self.rtc) end
    self:log("Next check UTC: " .. os.date("!%Y-%m-%d %H:%M:%S", epoch))
end

function Dashboard:start()
    if self.active then return end
    if type(self.config.url)~="string" or not self.config.url:match("^https://") then
        UIManager:show(InfoMessage:new{ text="请先在 dashboard/client.lua 中填写 HTTPS 图片地址。" })
        return
    end
    if not Device.wakeup_mgr then
        UIManager:show(InfoMessage:new{ text="未找到 Kindle 定时唤醒接口，请保留日志后检查。" })
        return
    end
    self.active = true
    -- Persist the original settings before changing them, including across crashes.
    if not self.state:readSetting("saved_settings") then
        local saved = {}
        for _, key in ipairs({"screensaver_type", "screensaver_show_message", "screensaver_delay"}) do
            saved[key] = { value=G_reader_settings:readSetting(key) }
        end
        self.state:saveSetting("saved_settings", saved)
    end
    self.state:saveSetting("enabled", true); self.state:flush()
    G_reader_settings:saveSetting("screensaver_type", "disable")
    G_reader_settings:saveSetting("screensaver_show_message", false)
    G_reader_settings:saveSetting("screensaver_delay", "disable")
    self:installWakeDiagnostics()
    self:log("Dashboard started; IPv4 transport v3; power=" .. self:powerState())
    self:showImage()
    self:arm(logic.nextUpdate(os.time()))
    self.retry_count = 0
    self:update()
end

function Dashboard:due()
    if not self.active or self.busy then return end
    if Device.screen_saver_mode then return end -- RTC callback will wake powerd.
    self.alarm_due = false
    self:update()
end

function Dashboard:download()
    local chunks, length = {}, 0
    local started = os.time()
    socketutil:set_timeout(10, 30)
    local ok, result, code = pcall(http.request, {
        url=self.config.url .. (self.config.url:find("?",1,true) and "&" or "?") .. "t=" .. os.time(),
        headers={ ["Cache-Control"]="no-cache" },
        create=transport.createIPv4,
        sink=function(chunk)
            if os.time()-started>30 then return nil, "download timed out" end
            if chunk then
                length=length+#chunk
                if length>2097152 then return nil, "image exceeds size limit" end
                chunks[#chunks+1]=chunk
            end
            return 1
        end,
    })
    socketutil:reset_timeout()
    if not ok or tonumber(code)~=200 then
        return false, "HTTP/IPv4 download failed: " .. tostring(ok and code or result)
    end
    local data = table.concat(chunks)
    if not logic.validPNG(data) then return false, "Invalid PNG or incorrect resolution" end
    local temp = root .. "dashboard.download.png"
    local f, err = io.open(temp, "wb")
    if not f then return false, tostring(err) end
    local written, write_err = f:write(data)
    local closed, close_err = f:close()
    if not written or not closed then os.remove(temp); return false, tostring(write_err or close_err) end
    local decoded, image = pcall(RenderImage.renderImageFile, RenderImage, temp, false)
    if not decoded or not image then os.remove(temp); return false, "PNG decoder rejected image" end
    local correct_size = image:getWidth()==758 and image:getHeight()==1024
    image:free()
    if not correct_size then os.remove(temp); return false, "Decoded image has wrong dimensions" end
    local same = false
    local previous = io.open(root .. "dashboard.png", "rb")
    if previous then same=previous:read("*a")==data; previous:close() end
    local renamed, rename_err = os.rename(temp, root .. "dashboard.png")
    if not renamed then os.remove(temp); return false, tostring(rename_err) end
    return true, same and "unchanged" or "updated"
end

function Dashboard:update()
    if not self.active or self.busy then return end
    self.busy = true
    UIManager:unschedule(self.sleep_timer)
    self:log("Checking cloud image")
    self.wifi_was_on = NetworkMgr:isWifiOn()
    self.transfer_attempt = 0
    self:networkDiagnostics()
    -- Keep powerd awake only for this bounded download attempt.
    os.execute("lipc-set-prop com.lab126.powerd preventScreenSaver 1")
    local function connected()
        if not self.active or not self.busy then return end
        UIManager:unschedule(self.connect_timeout)
        -- A restored Wi-Fi association can precede installation of its IPv4 route.
        UIManager:unschedule(self.transfer_timer)
        UIManager:scheduleIn(3, self.transfer_timer)
    end
    if NetworkMgr:isConnected() then
        connected()
    else
        UIManager:scheduleIn(55, self.connect_timeout)
        local ok, status = pcall(NetworkMgr.enableWifi, NetworkMgr, connected, false)
        if not ok or status==false then self:finish(false, "Wi-Fi could not connect") end
    end
end

function Dashboard:transfer()
    if not self.active or not self.busy then return end
    self.transfer_attempt = self.transfer_attempt+1
    self:log("IPv4 download attempt " .. self.transfer_attempt)
    local ok, success, message = pcall(self.download, self)
    message = ok and message or tostring(success)
    if not (ok and success) and self.transfer_attempt<3 then
        self:log("Download retry: " .. tostring(message))
        self:networkDiagnostics()
        UIManager:scheduleIn(5, self.transfer_timer)
        return
    end
    self:finish(ok and success, message)
end

function Dashboard:finish(success, message)
    if not self.busy then return end
    self.busy = false
    UIManager:unschedule(self.connect_timeout)
    UIManager:unschedule(self.transfer_timer)
    os.execute("lipc-set-prop com.lab126.powerd preventScreenSaver 0")
    if not self.wifi_was_on then pcall(NetworkMgr.disableWifi, NetworkMgr) end
    self:log((success and "OK: " or "FAILED: ") .. tostring(message))
    self.state:saveSetting("last_result", tostring(message)); self.state:flush()
    if not self.active then return end
    if success then self:showImage() end
    if (not success or message=="unchanged") and (self.retry_count or 0)<6 then
        self.retry_count=(self.retry_count or 0)+1
        self:arm(math.min(os.time()+600, logic.nextUpdate(os.time())))
    else
        self.retry_count=0
        self:arm(logic.nextUpdate(os.time()))
    end
    UIManager:scheduleIn(8, self.sleep_timer)
end

function Dashboard:onSuspend()
    if not self.active then return end
    self:log("Suspend; power=" .. self:powerState()
        .. " remaining=" .. tostring(self.next_epoch and self.next_epoch-os.time()))
    UIManager:unschedule(self.sleep_timer)
    UIManager:unschedule(self.timer)
end

function Dashboard:onResume()
    if not self.active then return end
    self:log("Resume; power=" .. self:powerState())
    if self.resume_timer then UIManager:unschedule(self.resume_timer) end
    self.resume_timer = function()
        if not self.active then return end
        if self.alarm_due or (self.next_epoch and self.next_epoch<=os.time()+20) then
            self:due()
        else
            self:arm(self.next_epoch or logic.nextUpdate(os.time()))
            UIManager:scheduleIn(60, self.sleep_timer)
        end
    end
    UIManager:scheduleIn(2, self.resume_timer)
end

function Dashboard:controls()
    if self.dialog then return end
    UIManager:unschedule(self.sleep_timer)
    local function close()
        UIManager:close(self.dialog); self.dialog=nil
    end
    self.dialog = ButtonDialog:new{
        title="桌面看板（点屏幕打开此菜单）",
        tap_close_callback=function()
            self.dialog=nil
            if self.active then UIManager:scheduleIn(8, self.sleep_timer) end
        end,
        buttons={
            {{text="立即更新", callback=function() close(); self.retry_count=0; self:update() end}},
            {{text="测试 90 秒后唤醒", callback=function()
                close(); self:arm(os.time()+90); UIManager:scheduleIn(2, self.sleep_timer)
            end}},
            {{text="退出看板，返回文件列表", callback=function() close(); self:stop() end}},
            {{text="继续展示", callback=function() close(); UIManager:scheduleIn(8, self.sleep_timer) end}},
        },
    }
    UIManager:show(self.dialog)
end

function Dashboard:stop()
    if not self.active then return end
    self.active = false
    if self.dialog then UIManager:close(self.dialog); self.dialog=nil end
    UIManager:unschedule(self.start_timer)
    UIManager:unschedule(self.timer)
    UIManager:unschedule(self.sleep_timer)
    UIManager:unschedule(self.connect_timeout)
    UIManager:unschedule(self.transfer_timer)
    if self.resume_timer then UIManager:unschedule(self.resume_timer) end
    if Device.wakeup_mgr then Device.wakeup_mgr:removeTasks(nil, self.rtc) end
    for name, hook in pairs(self.power_hooks or {}) do
        if Device.powerd[name]==hook.wrapper then Device.powerd[name]=hook.original end
    end
    self.power_hooks = nil
    if self.busy then self:finish(false, "Dashboard stopped") end
    if self.view then UIManager:close(self.view); self.view=nil end
    local saved = self.state:readSetting("saved_settings") or {}
    for key, entry in pairs(saved) do
        if entry.value==nil then G_reader_settings:delSetting(key)
        else G_reader_settings:saveSetting(key, entry.value) end
    end
    self.state:delSetting("saved_settings")
    self.state:saveSetting("enabled", false); self.state:flush()
    self:log("Dashboard stopped; original sleep settings restored")
end

function Dashboard:onCloseWidget() self:stop() end
return Dashboard
