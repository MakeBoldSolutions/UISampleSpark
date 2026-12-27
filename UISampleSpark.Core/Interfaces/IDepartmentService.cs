namespace UISampleSpark.Core.Interfaces;

/// <summary>Department mutations shared by API clients; employee assignments must remain valid.</summary>
public interface IDepartmentService
{
    /// <summary>Creates a department, or updates the department identified by id.</summary>
    Task<DepartmentResponse> SaveAsync(int? id, string? name, string? description, CancellationToken cancellationToken);

    /// <summary>Deletes an empty department; assigned employees prevent deletion.</summary>
    Task<DepartmentResponse> DeleteAsync(int id, CancellationToken cancellationToken);
}
