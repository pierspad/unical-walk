#if UNITY_EDITOR
using System.Collections.Generic;
using UnityEditor;
using UnityEngine;

public static class UnicalScene
{
    const string RootName = "UniCal_Campus";
    static readonly string[] Zones = {
        "terrain", "roads", "bridge", "cubi", "landmarks", "context", "props", "vegetation"
    };

    [MenuItem("Tools/UniCal Walk/Assemble Campus")]
    static void Assemble()
    {
        if (GameObject.Find(RootName) != null)
        {
            Debug.LogWarning("Campus già presente. Per aggiornare i GLB, sovrascrivi i file originali.");
            return;
        }
        var assets = new Dictionary<string, GameObject>();
        foreach (string zone in Zones)
        {
            string path = "Assets/UniCal/Models/unical_" + zone + ".glb";
            var asset = AssetDatabase.LoadAssetAtPath<GameObject>(path);
            if (asset == null || !PrefabUtility.IsPartOfPrefabAsset(asset))
            {
                Debug.LogError("Verifica glTFast e l'importazione di " + path);
                return;
            }
            assets.Add(zone, asset);
        }

        var root = new GameObject(RootName);
        try
        {
            foreach (string zone in Zones)
            {
                var instance = (GameObject)PrefabUtility.InstantiatePrefab(assets[zone], root.transform);
                instance.name = "unical_" + zone;
                if (zone == "vegetation" || zone == "props" || zone == "context") continue;
                foreach (var filter in instance.GetComponentsInChildren<MeshFilter>(true))
                {
                    if (!filter.sharedMesh || filter.GetComponent<Collider>()) continue;
                    var collider = filter.gameObject.AddComponent<MeshCollider>();
                    collider.sharedMesh = filter.sharedMesh;
                }
            }
            Undo.RegisterCreatedObjectUndo(root, "Assemble UniCal Campus");
            Selection.activeGameObject = root;
        }
        catch
        {
            Object.DestroyImmediate(root);
            throw;
        }
    }
}
#endif
