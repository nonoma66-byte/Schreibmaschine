-- SchreibmaschinePY Pandoc Lua-Filter: BibTeX-Zitate ([@key]) in Djot erkennen
local function parse_citation(raw)
  local doc = pandoc.read(raw, "markdown+citations")
  if doc and #doc.blocks == 1 then
    local blk = doc.blocks[1]
    if blk.t == "Para" or blk.t == "Plain" then
      local has_cite = false
      for _, el in ipairs(blk.content) do
        if el.t == "Cite" then
          has_cite = true
          for _, cit in ipairs(el.citations) do
            cit.note_num = 0
            cit.hash = 0
          end
        end
      end
      if has_cite then
        return blk.content
      end
    end
  end
  return nil
end

function Inlines(inlines)
  local out = pandoc.List()
  local i = 1
  local n = #inlines

  while i <= n do
    local el = inlines[i]
    if el.t == "Str" then
      local open_pos = el.text:find("%[")
      if open_pos then
        local prefix = el.text:sub(1, open_pos - 1)
        local buf = { el.text:sub(open_pos) }
        local j = i
        local close_pos = buf[1]:find("%]")
        local rest_after = ""

        if close_pos then
          rest_after = buf[1]:sub(close_pos + 1)
          buf[1] = buf[1]:sub(1, close_pos)
        else
          while j < n and not close_pos do
            j = j + 1
            local nxt = inlines[j]
            if nxt.t == "Str" then
              local cp = nxt.text:find("%]")
              if cp then
                table.insert(buf, nxt.text:sub(1, cp))
                rest_after = nxt.text:sub(cp + 1)
                close_pos = cp
              else
                table.insert(buf, nxt.text)
              end
            elseif nxt.t == "Space" or nxt.t == "SoftBreak" then
              table.insert(buf, " ")
            else
              break
            end
          end
        end

        local candidate = table.concat(buf)
        if close_pos and candidate:find("@[A-Za-z0-9_:-]+") then
          local parsed = parse_citation(candidate)
          if parsed then
            if prefix ~= "" then
              out:insert(pandoc.Str(prefix))
            end
            for _, p in ipairs(parsed) do
              out:insert(p)
            end
            if rest_after ~= "" then
              inlines[j] = pandoc.Str(rest_after)
              i = j
            else
              i = j + 1
            end
            goto continue
          end
        end
      end
    end

    out:insert(el)
    i = i + 1
    ::continue::
  end

  return out
end
