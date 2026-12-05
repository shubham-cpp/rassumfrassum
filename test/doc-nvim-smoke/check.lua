-- Run after init: wait for one initialized rass-python client, then
-- write the verdict to $RASS_SMOKE_OUT and quit.
local out = assert(os.getenv('RASS_SMOKE_OUT'))
local ms = tonumber(os.getenv('RASS_SMOKE_MS') or '15000')
local function clients()
  return vim.lsp.get_clients({ name = 'rass-python' })
end
local ok = vim.wait(ms, function()
  local cs = clients()
  return #cs > 0 and cs[1].initialized == true
end, 50)
local cs = clients()
local f = assert(io.open(out, 'w'))
f:write(string.format('ok=%s clients=%d initialized=%s\n', tostring(ok),
  #cs, tostring(cs[1] ~= nil and cs[1].initialized == true)))
f:close()
for _, c in ipairs(cs) do
  c:stop()
end
vim.wait(2000, function() return #clients() == 0 end, 50)
vim.cmd('qall!')
