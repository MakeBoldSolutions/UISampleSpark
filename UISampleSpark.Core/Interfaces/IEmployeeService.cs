
namespace UISampleSpark.Core.Interfaces;
/// <summary>
/// Interface IEmployeeService
/// </summary>
public interface IEmployeeService
{
    /// <summary>
    /// 
    /// </summary>
    /// <param name="namelist"></param>
    /// <returns></returns>
    Task<int> AddMultipleEmployeesAsync(string?[]? namelist);

    /// <summary>
    /// Counts every employee, so that a page of employees can show how many there are.
    /// </summary>
    /// <param name="token">The cancellation token.</param>
    /// <returns>The number of employees.</returns>
    Task<int> CountEmployeesAsync(CancellationToken token);

    /// <summary>
    /// Deletes the asynchronous.
    /// </summary>
    /// <param name="id">The identifier.</param>
    /// <param name="token">The cancellation token that can be used by other objects or threads to receive notice of cancellation.</param>
    /// <returns>Task&lt;EmployeeResponse&gt;.</returns>
    Task<EmployeeResponse> DeleteAsync(int id, CancellationToken token);

    /// <summary>
    /// Finds the by identifier asynchronous.
    /// </summary>
    /// <param name="id">The identifier.</param>
    /// <param name="token">The cancellation token that can be used by other objects or threads to receive notice of cancellation.</param>
    /// <returns>Task&lt;EmployeeModel&gt;.</returns>
    Task<EmployeeResponse> FindEmployeeByIdAsync(int id, CancellationToken token);
    /// <summary>
    /// Find the Department by the id
    /// </summary>
    /// <param name="id"></param>
    /// <param name="token"></param>
    /// <returns></returns>
    Task<DepartmentDto> FindDepartmentByIdAsync(int id, CancellationToken token);

    /// <summary>
    /// Lists the asynchronous.
    /// </summary>
    /// <param name="token">The cancellation token that can be used by other objects or threads to receive notice of cancellation.</param>
    /// <returns>Task&lt;IEnumerable&lt;EmployeeModel&gt;&gt;.</returns>
    Task<IEnumerable<EmployeeDto>> GetEmployeesAsync(PagingParameterModel paging, CancellationToken token);
    /// <summary>
    /// 
    /// </summary>
    /// <param name="token"></param>
    /// <returns></returns>
    Task<IEnumerable<DepartmentDto>> GetDepartmentsAsync(bool includeEmployees, CancellationToken token);

    /// <summary>
    /// Saves the asynchronous.
    /// </summary>
    /// <param name="employee">The employee.</param>
    /// <param name="token">The cancellation token that can be used by other objects or threads to receive notice of cancellation.</param>
    /// <returns>Task&lt;EmployeeResponse&gt;.</returns>
    Task<EmployeeResponse> SaveAsync(EmployeeDto? employee, CancellationToken token);
    /// <summary>
    /// 
    /// </summary>
    /// <param name="dept"></param>
    /// <param name="token"></param>
    /// <returns></returns>
    Task<DepartmentResponse> SaveAsync(DepartmentDto dept, CancellationToken token);
    /// <summary>
    /// Updates the asynchronous.
    /// </summary>
    /// <param name="id">The identifier.</param>
    /// <param name="employee">The employee.</param>
    /// <param name="token">The cancellation token that can be used by other objects or threads to receive notice of cancellation.</param>
    /// <returns>Task&lt;EmployeeResponse&gt;.</returns>
    Task<EmployeeResponse> UpdateAsync(int id, EmployeeDto? employee, CancellationToken token);
}
