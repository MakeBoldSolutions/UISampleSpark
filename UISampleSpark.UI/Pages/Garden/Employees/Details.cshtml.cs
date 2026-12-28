using UISampleSpark.Core.Interfaces;

namespace UISampleSpark.UI.Pages.Garden.Employees;

/// <summary>One employee.</summary>
/// <param name="service">Reads employees.</param>
public class DetailsModel(IEmployeeService service) : EmployeePageModel(service)
{
    /// <summary>Shows the employee, or a 404 page.</summary>
    /// <param name="id">The employee's id.</param>
    /// <param name="token">Stops the work when the visitor leaves.</param>
    public Task OnGetAsync(int id, CancellationToken token) => LoadAsync(id, token);
}
