-- Paste into Roblox Studio's Command Bar BEFORE "Export Selection".
-- Renames each accessory's Handle so the Blender rig script knows which body
-- part it belongs to, and whether it's layered clothing (which must bend).
--   Acc_<Name>__<BodyPart>      rigid accessory, follows one bone
--   Layered_<Name>__<BodyPart>  layered clothing, gets smooth weights
-- Only changes names in this scene; your friend's avatar is not affected.

local MODEL_NAME = "fighter_a"

local model = workspace:FindFirstChild(MODEL_NAME)
assert(model, "No model named " .. MODEL_NAME .. " in Workspace")

for _, acc in model:GetChildren() do
	if acc:IsA("Accessory") then
		local handle = acc:FindFirstChild("Handle") or acc:FindFirstChildWhichIsA("BasePart")
		if handle then
			local weld = handle:FindFirstChild("AccessoryWeld") or handle:FindFirstChildWhichIsA("Weld")
			local target = nil
			if weld then
				target = (weld.Part0 == handle) and weld.Part1 or weld.Part0
			end
			local layered = handle:FindFirstChildWhichIsA("WrapLayer") ~= nil
			local cleanName = acc.Name:gsub("[^%w]", "")
			handle.Name = (layered and "Layered_" or "Acc_") .. cleanName .. "__" .. (target and target.Name or "UpperTorso")
			print("Renamed:", handle.Name)
		end
	end
end

game:GetService("Selection"):Set({ model })
print("Ready: right-click the model in Explorer > Export Selection, save as .obj")
