// Place this script in Unity under Assets/Editor/UnicalPrefabSpawner.cs
// Menu: Tools -> UniCal Walk -> Spawn Prefabs from instances.json
// Every tree, lamppost, and bench becomes a real editable Unity Prefab:
// edit ONE prefab (e.g. Tree_Pine or Lamp_TwinGlobe) and all instances update!
#if UNITY_EDITOR
using System;
using System.Collections.Generic;
using System.IO;
using UnityEditor;
using UnityEngine;

[Serializable]
public class UnicalInstanceEntry
{
    public string prefab;
    public float[] pos;   // [x, y, z] in Unity Y-up metres
    public float yaw_deg; // rotation around Y
    public float scale;
}

[Serializable]
public class UnicalInstancesRoot
{
    public List<UnicalInstanceEntry> instances;
}

public class UnicalPrefabSpawner : EditorWindow
{
    public TextAsset instancesJson;
    public string prefabsFolder = "Assets/UniCal/Prefabs";

    [MenuItem("Tools/UniCal Walk/Spawn Prefabs")]
    static void Open() => GetWindow<UnicalPrefabSpawner>("UniCal Prefab Spawner");

    void OnGUI()
    {
        instancesJson = (TextAsset)EditorGUILayout.ObjectField("instances.json", instancesJson, typeof(TextAsset), false);
        prefabsFolder = EditorGUILayout.TextField("Prefabs Folder", prefabsFolder);
        if (GUILayout.Button("Spawn All Instances") && instancesJson != null)
        {
            SpawnAll();
        }
    }

    void SpawnAll()
    {
        var data = JsonUtility.FromJson<UnicalInstancesRoot>(instancesJson.text);
        if (data?.instances == null) { Debug.LogError("Invalid instances.json"); return; }

        var cache = new Dictionary<string, GameObject>();
        var root = new GameObject("UniCal_InstancedProps");
        int spawned = 0;

        foreach (var e in data.instances)
        {
            if (!cache.TryGetValue(e.prefab, out var prefab))
            {
                string path = Path.Combine(prefabsFolder, e.prefab + ".prefab").Replace("\\", "/");
                prefab = AssetDatabase.LoadAssetAtPath<GameObject>(path);
                if (prefab == null)
                {
                    // Fallback to raw GLB/asset if not converted to .prefab yet
                    string glbPath = Path.Combine(prefabsFolder, e.prefab + ".glb").Replace("\\", "/");
                    prefab = AssetDatabase.LoadAssetAtPath<GameObject>(glbPath);
                }
                cache[e.prefab] = prefab;
            }
            if (prefab == null) continue;

            var inst = (GameObject)PrefabUtility.InstantiatePrefab(prefab, root.transform);
            inst.transform.localPosition = new Vector3(e.pos[0], e.pos[1], e.pos[2]);
            inst.transform.localRotation = Quaternion.Euler(0f, e.yaw_deg, 0f);
            inst.transform.localScale = Vector3.one * (e.scale <= 0f ? 1f : e.scale);
            spawned++;
        }
        Debug.Log($"[UniCal] Spawned {spawned} linked prefab instances under {root.name}.");
    }
}
#endif
